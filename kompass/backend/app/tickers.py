"""Static directory of Oslo Bors tickers, used only to power the frontend's
ticker search/autocomplete -- NOT a source of live financial data (price,
market cap etc. from the CSV are a point-in-time snapshot and are
deliberately not exposed; /analyze and /historical always fetch live data
from Yahoo Finance for whichever ticker is selected).

Source: user-supplied export of all Oslo Bors-listed companies (2026-07-23).
Oslo Bors lists and delists companies over time, so this file will drift --
replace app/data/oslo_bors_tickers.csv with a fresh export when it goes stale.
"""

import csv
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

DATA_PATH = Path(__file__).parent / "data" / "oslo_bors_tickers.csv"


class TickerEntry(BaseModel):
    ticker: str  # Yahoo Finance format, e.g. "EQNR.OL"
    symbol: str  # bare Oslo Bors symbol, e.g. "EQNR"
    name: str


@lru_cache
def load_tickers() -> list[TickerEntry]:
    entries: list[TickerEntry] = []
    with open(DATA_PATH, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            symbol = (row.get("Ticker") or "").strip()
            name = (row.get("Selskap") or "").strip()
            if not symbol or not name:
                continue
            entries.append(TickerEntry(ticker=f"{symbol}.OL", symbol=symbol, name=name))
    return entries


def search_tickers(query: str | None) -> list[TickerEntry]:
    entries = load_tickers()
    if not query:
        return entries
    q = query.strip().lower()
    return [e for e in entries if q in e.symbol.lower() or q in e.name.lower()]
