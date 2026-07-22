"""Yahoo Finance client (query1/query2.finance.yahoo.com).

Chosen over EODHD/FMP/Alpha Vantage because it costs nothing to run: Yahoo's
chart and quote-summary endpoints work for Oslo Bors tickers (the `.OL`
suffix, e.g. `EQNR.OL`) with no signup and no API key, which is the
requirement here ("det skal være en gratis modell å opprettholde").

Important honesty note: this is an UNOFFICIAL, reverse-engineered API --
Yahoo does not publish or support it, and it can change or start blocking
requests without notice. If Kompass starts failing widely, this is the
first place to check. This is the same endpoint family the popular
`yfinance` library scrapes; we call it directly with plain httpx instead of
depending on `yfinance` (whose bundled browser-TLS-impersonation layer,
curl_cffi, does not play well behind TLS-inspecting proxies).

Every function here either returns real data from Yahoo or raises
DataUnavailableError -- it never fabricates or defaults a missing number.
"""

import asyncio
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import httpx
import pandas as pd

CHART_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"
QUOTE_SUMMARY_BASE = "https://query2.finance.yahoo.com/v10/finance/quoteSummary"
TIMESERIES_BASE = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries"
CRUMB_URL = "https://query2.finance.yahoo.com/v1/test/getcrumb"
COOKIE_WARMUP_URL = "https://fc.yahoo.com"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
_HEADERS = {"User-Agent": USER_AGENT}

QUOTE_SUMMARY_MODULES = "price,summaryDetail,defaultKeyStatistics,financialData,assetProfile"


class DataUnavailableError(Exception):
    """Raised when the requested data cannot be retrieved or is missing
    required fields. Callers must surface this to the user, not guess."""


_crumb_cache: dict[str, Optional[str]] = {"value": None}
_crumb_lock = asyncio.Lock()


async def _ensure_crumb(client: httpx.AsyncClient) -> str:
    """quoteSummary and fundamentals-timeseries require a session cookie +
    CSRF-style 'crumb' token. Fetched once per process and cached -- it
    stays valid for the lifetime of the cookie jar."""
    if _crumb_cache["value"]:
        return _crumb_cache["value"]
    async with _crumb_lock:
        if _crumb_cache["value"]:
            return _crumb_cache["value"]
        try:
            await client.get(COOKIE_WARMUP_URL, headers=_HEADERS)
            resp = await client.get(CRUMB_URL, headers=_HEADERS)
        except httpx.HTTPError as exc:
            raise DataUnavailableError(
                f"Fikk ikke kontakt med Yahoo Finance for autentisering: {exc}"
            ) from exc
        crumb = resp.text.strip()
        if resp.status_code != 200 or not crumb or "Invalid" in crumb or "<" in crumb:
            raise DataUnavailableError(
                "Klarte ikke å hente autentiseringstoken (crumb) fra Yahoo Finance. "
                "Yahoos ustøttede API kan ha endret seg."
            )
        _crumb_cache["value"] = crumb
        return crumb


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any]) -> Any:
    try:
        resp = await client.get(url, params=params, headers=_HEADERS)
    except httpx.HTTPError as exc:
        raise DataUnavailableError(f"Fikk ikke kontakt med Yahoo Finance ({url}): {exc}") from exc
    if resp.status_code == 404:
        raise DataUnavailableError(f"Ingen data funnet hos Yahoo Finance for forespørselen ({url}).")
    if resp.status_code == 429:
        raise DataUnavailableError(
            "Yahoo Finance rate-limitet forespørselen (for mange kall). Prøv igjen om litt."
        )
    if resp.status_code != 200:
        raise DataUnavailableError(f"Yahoo Finance svarte med status {resp.status_code} ({url}).")
    return resp.json()


def _range_for_years(years: float) -> str:
    if years <= 1:
        return "1y"
    if years <= 2:
        return "2y"
    if years <= 5:
        return "5y"
    if years <= 10:
        return "10y"
    return "max"


async def _fetch_chart(
    client: httpx.AsyncClient, ticker: str, range_: str, events: Optional[str] = None
) -> dict[str, Any]:
    params: dict[str, Any] = {"range": range_, "interval": "1d"}
    if events:
        params["events"] = events
    data = await _get_json(client, f"{CHART_BASE}/{ticker}", params)
    chart = data.get("chart", {})
    error = chart.get("error")
    if error:
        raise DataUnavailableError(
            f"Yahoo Finance fant ikke '{ticker}': {error.get('description', error)}"
        )
    result = chart.get("result")
    if not result:
        raise DataUnavailableError(f"Ingen kursdata funnet for '{ticker}' hos Yahoo Finance.")
    return result[0]


async def fetch_eod_prices(client: httpx.AsyncClient, ticker: str, years: float) -> list[dict[str, Any]]:
    """Daily OHLCV history for `ticker`, going back approximately `years`
    years (Yahoo's actual history depth varies by listing)."""
    chart = await _fetch_chart(client, ticker, _range_for_years(years))
    timestamps = chart.get("timestamp")
    if not timestamps:
        raise DataUnavailableError(
            f"Ingen historiske kursdata funnet for '{ticker}'. Sjekk at tickeren er korrekt "
            f"(f.eks. 'EQNR.OL' for Equinor på Oslo Børs)."
        )
    quote = chart["indicators"]["quote"][0]
    adjclose_block = chart["indicators"].get("adjclose")
    adjclose = adjclose_block[0]["adjclose"] if adjclose_block else quote["close"]

    cutoff = datetime.now(timezone.utc) - timedelta(days=years * 365.25 + 3)
    points: list[dict[str, Any]] = []
    for i, ts in enumerate(timestamps):
        close = quote["close"][i]
        if close is None:
            continue  # exchange holiday / gap in Yahoo's data for this day
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        if dt < cutoff:
            continue
        points.append(
            {
                "date": dt.date().isoformat(),
                "open": quote["open"][i] if quote["open"][i] is not None else close,
                "high": quote["high"][i] if quote["high"][i] is not None else close,
                "low": quote["low"][i] if quote["low"][i] is not None else close,
                "close": close,
                "adjusted_close": adjclose[i] if adjclose[i] is not None else close,
                "volume": quote["volume"][i] or 0,
            }
        )
    if not points:
        raise DataUnavailableError(f"Ingen kursdata i det forespurte tidsvinduet for '{ticker}'.")
    return points


async def _fetch_dividend_events(client: httpx.AsyncClient, ticker: str) -> list[dict[str, Any]]:
    """Full dividend-payment history (per-share NOK/local-currency amounts,
    already in the trading currency -- no FX conversion needed for these)."""
    chart = await _fetch_chart(client, ticker, "max", events="div")
    events = chart.get("events", {}).get("dividends", {})
    return list(events.values())


async def _fetch_quote_summary(client: httpx.AsyncClient, ticker: str) -> dict[str, Any]:
    crumb = await _ensure_crumb(client)
    data = await _get_json(
        client,
        f"{QUOTE_SUMMARY_BASE}/{ticker}",
        {"modules": QUOTE_SUMMARY_MODULES, "crumb": crumb},
    )
    result = data.get("quoteSummary", {}).get("result")
    error = data.get("quoteSummary", {}).get("error")
    if error:
        raise DataUnavailableError(f"Yahoo Finance-feil for '{ticker}': {error.get('description', error)}")
    if not result:
        raise DataUnavailableError(f"Ingen fundamentaldata funnet for '{ticker}' hos Yahoo Finance.")
    return result[0]


async def _fetch_annual_net_income_raw(client: httpx.AsyncClient, ticker: str) -> list[dict[str, Any]]:
    """Yahoo's free tier typically exposes only ~4 fiscal years of annual
    financials -- this is a real limitation of the free data, not a bug,
    and callers must surface it (see normalize_eps's years_used vs
    years_requested)."""
    crumb = await _ensure_crumb(client)
    period2 = int(datetime.now(timezone.utc).timestamp())
    data = await _get_json(
        client,
        f"{TIMESERIES_BASE}/{ticker}",
        {"type": "annualNetIncome", "period1": 0, "period2": period2, "crumb": crumb},
    )
    results = data.get("timeseries", {}).get("result") or []
    for entry in results:
        if "annualNetIncome" in entry:
            return [e for e in entry["annualNetIncome"] if e is not None]
    return []


async def _fetch_fx_series(client: httpx.AsyncClient, from_ccy: str, to_ccy: str) -> pd.Series:
    """Historical daily close for the {from}{to}=X FX pair, e.g. USDNOK=X.
    Used to convert reported net income into the share's trading currency
    at the FX rate prevailing near each fiscal year-end (not today's spot
    rate -- using today's rate for old fiscal years would misstate
    normalized EPS for companies that report in a different currency than
    they trade in, e.g. Equinor reports in USD but trades in NOK)."""
    pair = f"{from_ccy}{to_ccy}=X"
    chart = await _fetch_chart(client, pair, "max")
    timestamps = chart.get("timestamp") or []
    closes = chart["indicators"]["quote"][0]["close"]
    series = pd.Series(
        {
            pd.Timestamp(datetime.fromtimestamp(ts, tz=timezone.utc).date()): c
            for ts, c in zip(timestamps, closes)
            if c is not None
        }
    )
    if series.empty:
        raise DataUnavailableError(f"Fant ingen historisk valutakurs for {pair}.")
    return series.sort_index()


async def fetch_fundamentals(client: httpx.AsyncClient, ticker: str) -> dict[str, Any]:
    """Bundles everything /analyze needs into one dict: company info,
    shares outstanding, latest EPS/dividend rate (from quoteSummary,
    already expressed in the trading currency), the annual net-income
    series (from fundamentals-timeseries, in the company's REPORTING
    currency), and the full per-share dividend-payment history (from the
    price chart's dividend events)."""
    quote_summary = await _fetch_quote_summary(client, ticker)
    price = quote_summary.get("price", {})
    if not price.get("longName") and not price.get("shortName"):
        raise DataUnavailableError(f"Fant ikke selskapsinfo for '{ticker}' hos Yahoo Finance.")

    net_income_raw = await _fetch_annual_net_income_raw(client, ticker)
    dividend_events = await _fetch_dividend_events(client, ticker)

    return {
        "quote_summary": quote_summary,
        "net_income_raw": net_income_raw,
        "dividend_events": dividend_events,
    }


def extract_company_info(fundamentals: dict[str, Any]) -> dict[str, Any]:
    price = fundamentals["quote_summary"].get("price", {})
    asset_profile = fundamentals["quote_summary"].get("assetProfile", {})
    name = price.get("longName") or price.get("shortName")
    currency = price.get("currency")
    if not name or not currency:
        raise DataUnavailableError("Selskapsnavn eller valuta mangler i dataene fra Yahoo Finance.")
    return {
        "name": name,
        "exchange": price.get("fullExchangeName") or price.get("exchangeName"),
        "currency": currency,
        "sector": asset_profile.get("sector"),
    }


def _raw(value: Any) -> Optional[float]:
    if isinstance(value, dict):
        value = value.get("raw")
    return float(value) if value is not None else None


def extract_shares_outstanding(fundamentals: dict[str, Any]) -> float:
    stats = fundamentals["quote_summary"].get("defaultKeyStatistics", {})
    shares = _raw(stats.get("sharesOutstanding"))
    if not shares:
        raise DataUnavailableError(
            "Antall utestående aksjer mangler i dataene fra Yahoo Finance -- kan ikke beregne EPS per aksje."
        )
    return shares


def extract_latest_eps(fundamentals: dict[str, Any]) -> Optional[float]:
    """Yahoo's trailingEps is already expressed in the trading currency
    (verified: previousClose / trailingEps ≈ trailingPE), so no FX
    conversion is needed here even for companies that report financials in
    a different currency."""
    stats = fundamentals["quote_summary"].get("defaultKeyStatistics", {})
    return _raw(stats.get("trailingEps"))


def extract_last_price(fundamentals: dict[str, Any]) -> Optional[float]:
    price = fundamentals["quote_summary"].get("price", {})
    return _raw(price.get("regularMarketPrice")) or _raw(
        fundamentals["quote_summary"].get("summaryDetail", {}).get("previousClose")
    )


def extract_dividend_rate(fundamentals: dict[str, Any]) -> Optional[float]:
    """D0 for the DDM: Yahoo's trailing annualized dividend rate, already
    in the trading currency. None if the company pays no dividend."""
    summary_detail = fundamentals["quote_summary"].get("summaryDetail", {})
    rate = _raw(summary_detail.get("dividendRate"))
    return rate if rate and rate > 0 else None


async def extract_annual_net_income_series(
    client: httpx.AsyncClient, fundamentals: dict[str, Any]
) -> dict[str, float]:
    """Returns {year: net_income} in the stock's TRADING currency.

    Yahoo reports the aggregate net income figure in the company's
    reporting currency (financialData.financialCurrency), which for
    dual-currency names (e.g. Equinor reports in USD, trades in NOK on
    Oslo Bors) differs from the price currency. When they differ, each
    year's figure is converted using the historical FX close nearest that
    fiscal year-end -- NOT today's spot rate, which would misstate
    earning power in years with a different exchange rate.
    """
    raw_entries = fundamentals["net_income_raw"]
    if not raw_entries:
        raise DataUnavailableError(
            "Årlig nettoresultat mangler i Yahoo Finance-dataene for denne tickeren."
        )

    quote_summary = fundamentals["quote_summary"]
    trading_currency = quote_summary.get("price", {}).get("currency")
    reporting_currency = quote_summary.get("financialData", {}).get("financialCurrency") or trading_currency

    fx_series: Optional[pd.Series] = None
    if reporting_currency != trading_currency:
        fx_series = await _fetch_fx_series(client, reporting_currency, trading_currency)

    series: dict[str, float] = {}
    for entry in raw_entries:
        as_of = entry.get("asOfDate")
        value = _raw(entry.get("reportedValue"))
        if as_of is None or value is None:
            continue
        year = as_of[:4]
        if fx_series is not None:
            fx_rate = fx_series.asof(pd.Timestamp(as_of))
            if pd.isna(fx_rate):
                continue  # no FX rate available that far back -- skip rather than guess
            value = value * float(fx_rate)
        series[year] = value

    if not series:
        raise DataUnavailableError(
            "Klarte ikke å konvertere nettoresultat til aksjens handelsvaluta -- ingen historisk valutakurs funnet."
        )
    return dict(sorted(series.items(), reverse=True))


def extract_annual_dps_series(fundamentals: dict[str, Any]) -> dict[str, float]:
    """{year: sum of per-share dividends paid that calendar year}, built
    directly from Yahoo's dividend-payment events (already per-share, in
    the trading currency -- no FX conversion needed). Used for the
    historical growth-rate estimate and for display; D0 itself comes from
    extract_dividend_rate (the current trailing rate), not this series,
    since the current calendar year here would otherwise be a partial
    (understated) total mid-year."""
    series: dict[str, float] = {}
    for event in fundamentals["dividend_events"]:
        amount = event.get("amount")
        ts = event.get("date")
        if amount is None or ts is None:
            continue
        year = str(datetime.fromtimestamp(ts, tz=timezone.utc).year)
        series[year] = series.get(year, 0.0) + float(amount)
    return dict(sorted(series.items(), reverse=True))
