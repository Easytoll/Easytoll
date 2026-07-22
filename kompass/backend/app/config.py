from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # No API key needed: the data provider is Yahoo Finance's free,
    # unauthenticated (unofficial) chart/quote API. See app/data_provider.py.
    index_ticker: str = "OSEBX.OL"  # Oslo Bors Benchmark Index, used for beta regression
    frontend_origin: str = "http://localhost:5173"

    # Default macro assumptions for CAPM. These are NOT fetched live because
    # they are policy choices, not company facts -- the user adjusts them via
    # sliders in the UI. Values are reasonable starting points for NOK-
    # denominated Oslo Bors valuations as of the time of writing.
    default_risk_free_rate: float = 0.040   # ~ Norwegian 10Y govt bond yield
    default_equity_risk_premium: float = 0.050  # Damodaran-style mature-market ERP
    default_growth_rate: float = 0.02  # long-run GDP-like nominal growth, fallback only


@lru_cache
def get_settings() -> Settings:
    return Settings()
