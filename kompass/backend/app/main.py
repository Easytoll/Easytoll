from contextlib import asynccontextmanager
from datetime import date
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import data_provider, valuation
from .config import get_settings
from .data_provider import DataUnavailableError
from .schemas import (
    AnalyzeResponse,
    BacktestResponse,
    BacktestStats,
    HistoricalPricePoint,
    HistoricalResponse,
    ValuationAssumptions,
    ValuationResult,
)
from .backtest import run_backtest
from .tickers import TickerEntry, search_tickers

http_client: httpx.AsyncClient | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global http_client
    http_client = httpx.AsyncClient(timeout=30.0)
    yield
    await http_client.aclose()


app = FastAPI(title="Kompass API", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/tickers", response_model=list[TickerEntry])
async def tickers(query: Optional[str] = Query(default=None)):
    """Directory of all Oslo Bors tickers, for the frontend's search/
    autocomplete. Not a source of live data -- see app/tickers.py."""
    return search_tickers(query)


@app.get("/historical/{ticker}", response_model=HistoricalResponse)
async def historical(ticker: str, years: int = Query(10, ge=1, le=30)):
    try:
        raw = await data_provider.fetch_eod_prices(http_client, ticker, years)
        fundamentals = await data_provider.fetch_fundamentals(http_client, ticker)
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    currency = data_provider.extract_company_info(fundamentals)["currency"]
    points = [
        HistoricalPricePoint(
            date=row["date"],
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
            adjusted_close=row["adjusted_close"],
            volume=row.get("volume") or 0,
        )
        for row in raw
    ]
    span_days = (date.fromisoformat(points[-1].date) - date.fromisoformat(points[0].date)).days
    return HistoricalResponse(
        ticker=ticker.upper(),
        currency=currency,
        years_requested=years,
        years_available=round(span_days / 365.25, 1),
        points=points,
    )


@app.get("/analyze/{ticker}", response_model=AnalyzeResponse)
async def analyze(
    ticker: str,
    risk_free_rate: float = Query(default=None, ge=0, le=0.30),
    equity_risk_premium: float = Query(default=None, ge=0, le=0.20),
    beta_override: Optional[float] = Query(default=None),
    growth_rate: Optional[float] = Query(default=None, ge=-0.10, le=0.15),
    eps_mode: str = Query(default="latest", pattern="^(latest|normalized)$"),
    normalize_years: int = Query(default=10, ge=3, le=15),
    beta_years: int = Query(default=5, ge=1, le=15),
):
    rf = risk_free_rate if risk_free_rate is not None else settings.default_risk_free_rate
    erp = equity_risk_premium if equity_risk_premium is not None else settings.default_equity_risk_premium

    try:
        fundamentals = await data_provider.fetch_fundamentals(http_client, ticker)
        company = data_provider.extract_company_info(fundamentals)
        shares_outstanding = data_provider.extract_shares_outstanding(fundamentals)
        net_income_by_year = await data_provider.extract_annual_net_income_series(http_client, fundamentals)
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    eps_latest = data_provider.extract_latest_eps(fundamentals)
    dps_by_year = data_provider.extract_annual_dps_series(fundamentals)
    dividend_rate = data_provider.extract_dividend_rate(fundamentals)
    last_price = data_provider.extract_last_price(fundamentals)

    warnings: list[str] = []

    beta_source = "override"
    beta_value = beta_override
    if beta_value is None:
        try:
            stock_prices = await data_provider.fetch_eod_prices(http_client, ticker, beta_years)
            index_prices = await data_provider.fetch_eod_prices(
                http_client, settings.index_ticker, beta_years
            )
            beta_result = valuation.compute_beta(stock_prices, index_prices)
            if beta_result.beta is not None and valuation.BETA_PLAUSIBLE_RANGE[0] <= beta_result.beta <= valuation.BETA_PLAUSIBLE_RANGE[1]:
                beta_value = beta_result.beta
                beta_source = "regression"
            elif beta_result.beta is not None:
                beta_value = 1.0
                beta_source = "override"
                warnings.append(
                    f"Beta-regresjonen ga en urealistisk verdi ({beta_result.beta:.2f}), sannsynligvis pga. "
                    f"tynn eller uregelmessig handel i aksjen -- bruker nøytral beta=1.0 i stedet. Juster manuelt."
                )
            else:
                beta_value = 1.0
                beta_source = "override"
                warnings.append(
                    f"For lite overlappende kurshistorikk ({beta_result.n_observations} uker) til å "
                    f"regne beta mot {settings.index_ticker} -- bruker nøytral beta=1.0. Juster manuelt."
                )
        except DataUnavailableError as exc:
            beta_value = 1.0
            beta_source = "override"
            warnings.append(f"Kunne ikke hente kursdata for beta-beregning ({exc}) -- bruker beta=1.0.")

    growth_source = "override"
    growth_value = growth_rate
    if growth_value is None:
        historical_g = valuation.historical_dps_cagr(dps_by_year)
        if historical_g is not None:
            growth_value = historical_g
            growth_source = "historical_dps_cagr"
        else:
            growth_value = settings.default_growth_rate
            growth_source = "fallback_default"
            warnings.append(
                "Utbyttehistorikken gir ikke et pålitelig vekstrate-estimat (for lite historikk, eller en "
                "urealistisk høy/lav verdi -- typisk for uregelmessige spesialutbytter) -- bruker konservativ "
                f"standardverdi ({settings.default_growth_rate:.1%})."
            )

    bundle = valuation.build_valuation(
        risk_free_rate=rf,
        equity_risk_premium=erp,
        beta=beta_value,
        beta_source=beta_source,
        growth_rate=growth_value,
        growth_rate_source=growth_source,
        eps_latest=eps_latest,
        net_income_by_year=net_income_by_year,
        shares_outstanding=shares_outstanding,
        dps_by_year=dps_by_year,
        dps_latest_override=dividend_rate,
        eps_mode=eps_mode,
        normalize_years_requested=normalize_years,
    )
    bundle.warnings = warnings + bundle.warnings

    eps_history = {
        year: net_income / shares_outstanding for year, net_income in net_income_by_year.items()
    }

    return AnalyzeResponse(
        ticker=ticker.upper(),
        company_name=company["name"],
        exchange=company["exchange"] or "",
        currency=company["currency"],
        sector=company["sector"],
        last_price=last_price,
        shares_outstanding=shares_outstanding,
        assumptions=ValuationAssumptions(
            risk_free_rate=rf,
            equity_risk_premium=erp,
            beta=beta_value,
            beta_source=beta_source,
            growth_rate=growth_value,
            growth_rate_source=growth_source,
            eps_mode=eps_mode,
            normalize_years_requested=normalize_years,
            normalize_years_used=bundle.normalize_years_used,
        ),
        valuation=ValuationResult(
            discount_rate=bundle.discount_rate,
            eps_latest=bundle.eps_latest,
            eps_normalized=bundle.eps_normalized,
            eps_used=bundle.eps_used,
            dps_latest=bundle.dps_latest,
            epv_per_share=bundle.epv,
            epv_note=bundle.epv_note,
            ddm_per_share=bundle.ddm,
            ddm_note=bundle.ddm_note,
            steps=bundle.steps,
            warnings=bundle.warnings,
        ),
        eps_history=eps_history,
        dps_history=dps_by_year,
    )


@app.get("/backtest/{ticker}", response_model=BacktestResponse)
async def backtest(
    ticker: str,
    strategy: str = Query(default="momentum", pattern="^(momentum|mean_reversion)$"),
    years: int = Query(default=10, ge=1, le=30),
    lookback: int = Query(default=252, ge=20, le=1000),
    skip: int = Query(default=21, ge=0, le=200),
    zscore_window: int = Query(default=20, ge=5, le=250),
):
    try:
        raw = await data_provider.fetch_eod_prices(http_client, ticker, years)
    except DataUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        result = run_backtest(
            raw, strategy=strategy, lookback=lookback, skip=skip, zscore_window=zscore_window
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return BacktestResponse(
        ticker=ticker.upper(),
        strategy=strategy,
        params={"lookback": lookback, "skip": skip, "zscore_window": zscore_window, "years": years},
        dates=result["dates"],
        equity_curve_strategy=result["equity_curve_strategy"],
        equity_curve_buy_hold=result["equity_curve_buy_hold"],
        signal_series=result["signal_series"],
        strategy_stats=BacktestStats(**result["strategy_stats"].__dict__),
        buy_hold_stats=BacktestStats(**result["buy_hold_stats"].__dict__),
    )
