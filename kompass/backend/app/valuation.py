"""Kompass valuation math: CAPM discount rate, cyclically-normalized EPS,
Earnings Power Value (EPV), and the Gordon Growth Dividend Discount Model
(DDM). Every formula is implemented exactly as commented -- the frontend
mirrors these same formulas for live slider feedback (see
frontend/src/lib/valuation.js) but this module is the source of truth.
"""

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats

from .schemas import StepDetail

MIN_WEEKLY_OBS_FOR_BETA = 52  # require at least ~1 year of weekly return pairs

# A regression beta outside this range on a real, liquid stock would be
# extraordinary; in practice it means thin/erratic trading dominated the
# regression (seen e.g. on illiquid micro-caps), not a genuine systematic-
# risk signal. Callers should fall back rather than feed it into CAPM.
BETA_PLAUSIBLE_RANGE = (-3.0, 5.0)


@dataclass
class BetaResult:
    beta: Optional[float]
    n_observations: int
    r_squared: Optional[float]


def _weekly_returns(points: list[dict], date_key: str = "date", price_key: str = "adjusted_close") -> pd.Series:
    df = pd.DataFrame(points)
    df[date_key] = pd.to_datetime(df[date_key])
    df = df.set_index(date_key).sort_index()
    weekly_close = df[price_key].resample("W-FRI").last().dropna()
    returns = weekly_close.pct_change().dropna()
    return returns


def compute_beta(stock_points: list[dict], index_points: list[dict]) -> BetaResult:
    """beta = Cov(R_stock, R_market) / Var(R_market), estimated via OLS
    regression of weekly stock returns on weekly index returns (the slope
    of the regression line equals the CAPM beta by definition).

    Weekly (not daily) returns are used to reduce microstructure noise
    (bid/ask bounce, thin trading) that inflates/deflates beta for
    small/mid-cap Oslo Bors names.
    """
    stock_returns = _weekly_returns(stock_points)
    index_returns = _weekly_returns(index_points)

    aligned = pd.concat(
        [stock_returns.rename("stock"), index_returns.rename("market")], axis=1
    ).dropna()

    if len(aligned) < MIN_WEEKLY_OBS_FOR_BETA:
        return BetaResult(beta=None, n_observations=len(aligned), r_squared=None)

    slope, intercept, r_value, p_value, std_err = stats.linregress(
        aligned["market"], aligned["stock"]
    )
    return BetaResult(beta=float(slope), n_observations=len(aligned), r_squared=float(r_value**2))


def capm_discount_rate(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    """r = Rf + beta x ERP  (Capital Asset Pricing Model, Sharpe 1964 / Lintner 1965)."""
    return risk_free_rate + beta * equity_risk_premium


def normalize_eps(
    net_income_by_year: dict[str, float], shares_outstanding: float, n_years: int
) -> tuple[float, int]:
    """Cyclically-normalized EPS = mean over the trailing N fiscal years of
    (net income_i / CURRENT shares outstanding).

    Using the current (not historical) share count for every year removes
    distortion from buybacks/share issuance over the window, so the average
    reflects earning power per share as it stands today -- this matters for
    cyclical names (shipping, oil & gas) where a single year's EPS can be a
    trough or a peak, not a representative figure.

    Returns (normalized_eps, years_actually_used) -- years_actually_used may
    be less than n_years if the ticker has less reporting history, and the
    caller must surface that explicitly rather than silently accept it.
    """
    years_sorted = sorted(net_income_by_year.keys(), reverse=True)[:n_years]
    if not years_sorted:
        raise ValueError("Ingen årsresultater tilgjengelig for normalisering.")
    eps_values = [net_income_by_year[y] / shares_outstanding for y in years_sorted]
    return float(np.mean(eps_values)), len(years_sorted)


MAX_PLAUSIBLE_DPS_GROWTH = 0.20  # Gordon Growth assumes a modest, sustainable PERPETUAL rate


def historical_dps_cagr(dps_by_year: dict[str, float]) -> Optional[float]:
    """g = (DPS_end / DPS_start)^(1/n) - 1, i.e. the compound annual growth
    rate of dividends per share over the available history. Returns None
    (not a guessed number) if there isn't enough history, DPS_start <= 0,
    or the result exceeds MAX_PLAUSIBLE_DPS_GROWTH: a perpetual growth rate
    is meant to be a modest, sustainable long-run figure, and a raw CAGR
    over a short/volatile dividend history (e.g. shipping companies with
    irregular special dividends) can produce triple-digit numbers that are
    not a usable DDM input -- using one anyway would silently misrepresent
    fair value rather than fail explicitly.
    """
    years_sorted = sorted(dps_by_year.keys())
    if len(years_sorted) < 3:
        return None
    dps_start = dps_by_year[years_sorted[0]]
    dps_end = dps_by_year[years_sorted[-1]]
    n = len(years_sorted) - 1
    if dps_start <= 0 or dps_end <= 0 or n <= 0:
        return None
    g = float((dps_end / dps_start) ** (1 / n) - 1)
    if abs(g) > MAX_PLAUSIBLE_DPS_GROWTH:
        return None
    return g


def epv_per_share(normalized_or_latest_eps: float, discount_rate: float) -> float:
    """Earnings Power Value per share (Greenwald), no-growth case:
    EPV = E / r
    where E is the sustainable/normalized EPS and r is the CAPM discount
    rate. This capitalizes current earning power as a perpetuity and
    deliberately assigns zero value to speculative future growth.
    """
    if discount_rate <= 0:
        raise ValueError("Diskonteringsrenten må være positiv for EPV.")
    return normalized_or_latest_eps / discount_rate


def ddm_gordon_growth(dps_latest: float, growth_rate: float, discount_rate: float) -> float:
    """Gordon Growth Model (single-stage DDM):
    V0 = D1 / (r - g) = D0 x (1 + g) / (r - g)
    where D0 is the latest known dividend per share, g is the assumed
    perpetual growth rate of dividends, and r is the CAPM discount rate.
    Requires r > g (else the perpetuity does not converge).
    """
    if discount_rate <= growth_rate:
        raise ValueError("Diskonteringsrenten (r) må være høyere enn vekstraten (g).")
    return dps_latest * (1 + growth_rate) / (discount_rate - growth_rate)


@dataclass
class ValuationBundle:
    discount_rate: float
    eps_latest: Optional[float]
    eps_normalized: Optional[float]
    normalize_years_used: int
    eps_used: Optional[float]
    dps_latest: Optional[float]
    epv: Optional[float]
    epv_note: Optional[str]
    ddm: Optional[float]
    ddm_note: Optional[str]
    steps: list[StepDetail] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def build_valuation(
    *,
    risk_free_rate: float,
    equity_risk_premium: float,
    beta: float,
    beta_source: str,
    growth_rate: float,
    growth_rate_source: str,
    eps_latest: Optional[float],
    net_income_by_year: dict[str, float],
    shares_outstanding: float,
    dps_by_year: dict[str, float],
    dps_latest_override: Optional[float] = None,
    eps_mode: str,
    normalize_years_requested: int,
) -> ValuationBundle:
    warnings: list[str] = []
    steps: list[StepDetail] = []

    discount_rate = capm_discount_rate(risk_free_rate, beta, equity_risk_premium)
    steps.append(
        StepDetail(
            label="CAPM-diskonteringsrente",
            formula="r = Rf + β × ERP",
            inputs={"Rf": risk_free_rate, "β": beta, "ERP": equity_risk_premium, "kilde_beta": beta_source},
            result=discount_rate,
            unit="andel (0.10 = 10%)",
        )
    )

    eps_normalized: Optional[float] = None
    normalize_years_used = 0
    try:
        eps_normalized, normalize_years_used = normalize_eps(
            net_income_by_year, shares_outstanding, normalize_years_requested
        )
        steps.append(
            StepDetail(
                label=f"Syklus-normalisert EPS ({normalize_years_used} år)",
                formula="EPS_norm = mean(NetInntekt_i / AksjerUtestående_nå) for de siste N årene",
                inputs={"N_forespurt": normalize_years_requested, "N_brukt": normalize_years_used},
                result=eps_normalized,
                unit="NOK/aksje",
                note=None
                if normalize_years_used >= normalize_years_requested
                else f"Kun {normalize_years_used} av {normalize_years_requested} år tilgjengelig i rapporterte data.",
            )
        )
        if normalize_years_used < normalize_years_requested:
            warnings.append(
                f"Kun {normalize_years_used} års regnskapshistorikk tilgjengelig for normalisering "
                f"(ba om {normalize_years_requested})."
            )
    except ValueError as exc:
        warnings.append(str(exc))

    eps_used = eps_normalized if eps_mode == "normalized" else eps_latest
    if eps_used is None:
        warnings.append("Ingen EPS tilgjengelig for valgt modus -- EPV kan ikke beregnes.")

    epv_value: Optional[float] = None
    epv_note: Optional[str] = None
    if eps_used is not None:
        try:
            epv_value = epv_per_share(eps_used, discount_rate)
            steps.append(
                StepDetail(
                    label="Earnings Power Value (EPV) per aksje",
                    formula="EPV = EPS_brukt / r",
                    inputs={"EPS_brukt": eps_used, "r": discount_rate, "eps_modus": eps_mode},
                    result=epv_value,
                    unit="NOK/aksje",
                    note=None
                    if eps_used > 0
                    else (
                        "EPS er negativ -- EPV-metoden (Greenwald) forutsetter bærekraftig POSITIV "
                        "inntjening. Et negativt tall her er ikke en meningsfull verdivurdering, bare "
                        "det direkte resultatet av formelen -- tolk det som at EPV ikke er anvendelig "
                        "for dette selskapet akkurat nå."
                    ),
                )
            )
            if eps_used <= 0:
                warnings.append(
                    "EPS er negativ -- EPV er ikke meningsfullt her (metoden forutsetter positiv, "
                    "bærekraftig inntjening). Tallet vises kun for gjennomsiktighet."
                )
        except ValueError as exc:
            epv_note = str(exc)
    else:
        epv_note = "Mangler EPS-input."

    if dps_latest_override is not None:
        dps_latest = dps_latest_override
    else:
        dps_latest = dps_by_year.get(max(dps_by_year.keys()), None) if dps_by_year else None
    ddm_value: Optional[float] = None
    ddm_note: Optional[str] = None
    if dps_latest is not None and dps_latest > 0:
        try:
            ddm_value = ddm_gordon_growth(dps_latest, growth_rate, discount_rate)
            steps.append(
                StepDetail(
                    label="Gordon Growth / Dividend Discount Model",
                    formula="V0 = D0 × (1 + g) / (r - g)",
                    inputs={
                        "D0": dps_latest,
                        "g": growth_rate,
                        "r": discount_rate,
                        "kilde_g": growth_rate_source,
                    },
                    result=ddm_value,
                    unit="NOK/aksje",
                )
            )
        except ValueError as exc:
            ddm_note = str(exc)
    else:
        ddm_note = "Selskapet betaler ikke (eller rapporterer ikke) utbytte -- DDM er ikke anvendelig."

    return ValuationBundle(
        discount_rate=discount_rate,
        eps_latest=eps_latest,
        eps_normalized=eps_normalized,
        normalize_years_used=normalize_years_used,
        eps_used=eps_used,
        dps_latest=dps_latest,
        epv=epv_value,
        epv_note=epv_note,
        ddm=ddm_value,
        ddm_note=ddm_note,
        steps=steps,
        warnings=warnings,
    )
