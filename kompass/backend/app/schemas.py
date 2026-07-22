from typing import Literal, Optional

from pydantic import BaseModel, Field

EpsMode = Literal["latest", "normalized"]
Strategy = Literal["momentum", "mean_reversion"]


class HistoricalPricePoint(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    adjusted_close: float
    volume: int


class HistoricalResponse(BaseModel):
    ticker: str
    currency: str
    years_requested: int
    years_available: float
    points: list[HistoricalPricePoint]


class StepDetail(BaseModel):
    """One line of the valuation walkthrough, shown verbatim in the UI."""

    label: str
    formula: str
    inputs: dict[str, float | str | None]
    result: Optional[float]
    unit: str = ""
    note: Optional[str] = None


class ValuationAssumptions(BaseModel):
    risk_free_rate: float = Field(..., description="Rf, annualized, e.g. 0.04 for 4%")
    equity_risk_premium: float = Field(..., description="ERP, annualized, e.g. 0.05 for 5%")
    beta: float
    beta_source: Literal["regression", "override"]
    growth_rate: float = Field(..., description="g used in Gordon Growth / DDM")
    growth_rate_source: Literal["historical_dps_cagr", "fallback_default", "override"]
    eps_mode: EpsMode
    normalize_years_requested: int
    normalize_years_used: int


class ValuationResult(BaseModel):
    discount_rate: float
    eps_latest: Optional[float]
    eps_normalized: Optional[float]
    eps_used: Optional[float]
    dps_latest: Optional[float]
    epv_per_share: Optional[float]
    epv_note: Optional[str] = None
    ddm_per_share: Optional[float]
    ddm_note: Optional[str] = None
    steps: list[StepDetail]
    warnings: list[str] = []


class AnalyzeResponse(BaseModel):
    ticker: str
    company_name: str
    exchange: str
    currency: str
    sector: Optional[str] = None
    last_price: Optional[float] = None
    shares_outstanding: Optional[float] = None
    assumptions: ValuationAssumptions
    valuation: ValuationResult
    eps_history: dict[str, float] = Field(
        default_factory=dict, description="year -> EPS (net income / current shares), most recent first"
    )
    dps_history: dict[str, float] = Field(default_factory=dict)


class BacktestStats(BaseModel):
    cagr: Optional[float]
    volatility_annualized: Optional[float]
    sharpe_ratio: Optional[float]
    max_drawdown: Optional[float]
    win_rate: Optional[float]
    n_trades: int
    time_in_market: float


class BacktestResponse(BaseModel):
    ticker: str
    strategy: Strategy
    params: dict[str, float | int]
    dates: list[str]
    equity_curve_strategy: list[float]
    equity_curve_buy_hold: list[float]
    signal_series: list[float]
    strategy_stats: BacktestStats
    buy_hold_stats: BacktestStats
