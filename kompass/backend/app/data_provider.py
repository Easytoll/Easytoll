"""EOD Historical Data (eodhd.com) client.

Chosen over Alpha Vantage (poor Oslo Bors coverage, 5 req/min free-tier limit)
and Financial Modeling Prep (inconsistent coverage of Nordic small/mid caps)
because EODHD has explicit, reliable support for the .OL exchange suffix and
ships multi-year annual financial statements, which the cyclical EPS
normalization needs.

Every function here either returns real data from the API or raises
DataUnavailableError -- it never fabricates or defaults a missing number.
"""

from datetime import date, timedelta
from typing import Any, Optional

import httpx

from .config import get_settings

BASE_URL = "https://eodhd.com/api"


class DataUnavailableError(Exception):
    """Raised when the requested data cannot be retrieved or is missing
    required fields. Callers must surface this to the user, not guess."""


async def _get(client: httpx.AsyncClient, path: str, params: dict[str, Any]) -> Any:
    settings = get_settings()
    query = {"api_token": settings.eodhd_api_key, "fmt": "json", **params}
    try:
        resp = await client.get(f"{BASE_URL}{path}", params=query)
    except httpx.HTTPError as exc:
        raise DataUnavailableError(
            f"Fikk ikke kontakt med EODHD ({path}): {exc}. Sjekk nettverkstilkobling og API-nøkkel."
        ) from exc
    if resp.status_code == 404:
        raise DataUnavailableError(f"Ingen data funnet for forespørselen ({path}).")
    if resp.status_code == 401 or resp.status_code == 403:
        raise DataUnavailableError(
            "EODHD avviste API-nøkkelen eller planen din mangler tilgang til dette endepunktet."
        )
    resp.raise_for_status()
    data = resp.json()
    if data in (None, [], {}):
        raise DataUnavailableError(f"Tomt svar fra EODHD for {path}.")
    return data


async def fetch_eod_prices(
    client: httpx.AsyncClient, ticker: str, years: int
) -> list[dict[str, Any]]:
    to_date = date.today()
    from_date = to_date - timedelta(days=int(years * 365.25) + 10)
    data = await _get(
        client,
        f"/eod/{ticker}",
        {"period": "d", "from": from_date.isoformat(), "to": to_date.isoformat()},
    )
    if not isinstance(data, list) or len(data) == 0:
        raise DataUnavailableError(
            f"Ingen historiske kursdata funnet for '{ticker}'. Sjekk at tickeren er korrekt "
            f"(f.eks. 'EQNR.OL' for Equinor på Oslo Børs)."
        )
    return data


async def fetch_fundamentals(client: httpx.AsyncClient, ticker: str) -> dict[str, Any]:
    data = await _get(client, f"/fundamentals/{ticker}", {})
    if "General" not in data:
        raise DataUnavailableError(
            f"Fundamentaldata for '{ticker}' mangler forventet struktur (ingen 'General'-seksjon)."
        )
    return data


def extract_company_info(fundamentals: dict[str, Any]) -> dict[str, Any]:
    general = fundamentals.get("General", {})
    name = general.get("Name")
    exchange = general.get("Exchange")
    currency = general.get("CurrencyCode")
    sector = general.get("Sector")
    if not name or not currency:
        raise DataUnavailableError("Selskapsnavn eller valuta mangler i fundamentaldataene.")
    return {"name": name, "exchange": exchange, "currency": currency, "sector": sector}


def extract_shares_outstanding(fundamentals: dict[str, Any]) -> float:
    highlights = fundamentals.get("Highlights", {}) or {}
    shares = highlights.get("SharesOutstanding")
    if not shares:
        shares_stats = fundamentals.get("SharesStats", {}) or {}
        shares = shares_stats.get("SharesOutstanding")
    if not shares:
        raise DataUnavailableError(
            "Antall utestående aksjer mangler i fundamentaldataene -- kan ikke beregne EPS per aksje."
        )
    return float(shares)


def extract_annual_net_income_series(fundamentals: dict[str, Any]) -> dict[str, float]:
    """Returns {year: net_income} for as many fiscal years as EODHD reports
    (typically up to ~10-15 for larger caps, fewer for small caps)."""
    try:
        yearly = fundamentals["Financials"]["Income_Statement"]["yearly"]
    except KeyError as exc:
        raise DataUnavailableError(
            "Årlig resultatregnskap mangler i fundamentaldataene for denne tickeren."
        ) from exc
    series: dict[str, float] = {}
    for report_date, entry in yearly.items():
        net_income = entry.get("netIncome")
        if net_income is not None:
            year = report_date[:4]
            series[year] = float(net_income)
    if not series:
        raise DataUnavailableError(
            "Ingen årlige nettoresultat-tall funnet -- kan ikke beregne EPS."
        )
    return dict(sorted(series.items(), reverse=True))


def extract_annual_dps_series(fundamentals: dict[str, Any]) -> dict[str, float]:
    """Returns {year: dividend_per_share} derived from cash flow statements
    (dividendsPaid / shares outstanding). Not all companies pay dividends;
    an empty dict is valid and must be handled by the caller (DDM = N/A),
    not treated as an error."""
    try:
        yearly = fundamentals["Financials"]["Cash_Flow"]["yearly"]
    except KeyError:
        return {}
    try:
        shares = extract_shares_outstanding(fundamentals)
    except DataUnavailableError:
        return {}
    series: dict[str, float] = {}
    for report_date, entry in yearly.items():
        dividends_paid = entry.get("dividendsPaid")
        if dividends_paid is not None and float(dividends_paid) != 0:
            year = report_date[:4]
            series[year] = abs(float(dividends_paid)) / shares
    return dict(sorted(series.items(), reverse=True))


def extract_latest_eps(fundamentals: dict[str, Any]) -> Optional[float]:
    highlights = fundamentals.get("Highlights", {}) or {}
    eps = highlights.get("EarningsShare") or highlights.get("DilutedEpsTTM")
    return float(eps) if eps is not None else None


def extract_last_price(fundamentals: dict[str, Any]) -> Optional[float]:
    highlights = fundamentals.get("Highlights", {}) or {}
    price = highlights.get("PreviousClose")
    return float(price) if price is not None else None
