"""Rule-based, purely quantitative signals and a vectorized backtest engine.
No fundamentals, sentiment, or discretion involved -- price and volume only.

Look-ahead bias guard: a signal computed using data through day t's close
determines the position held during day t+1 (see `.shift(1)` in
`run_backtest`). The trading day's return is only ever multiplied by a
position decided before that day started.
"""

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def _to_series(points: list[dict]) -> pd.Series:
    df = pd.DataFrame(points)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    return df["adjusted_close"].astype(float)


def momentum_signal(prices: pd.Series, lookback: int = 252, skip: int = 21) -> pd.Series:
    """Classic 12-1 month momentum (Jegadeesh & Titman, 1993):
    signal_t = P[t - skip] / P[t - lookback] - 1
    i.e. the trailing return over the `lookback` window, excluding the most
    recent `skip` days (removes short-term reversal effects). Long/flat rule:
    position = 1 if signal_t > 0 else 0.
    """
    past_far = prices.shift(skip)
    past_near = prices.shift(lookback)
    return past_far / past_near - 1


def mean_reversion_zscore(prices: pd.Series, window: int = 20) -> pd.Series:
    """z_t = (P_t - SMA_window(P)_t) / STD_window(P)_t
    Long/flat rule: position = 1 if z_t < -1 (price is one std dev below its
    trailing mean -- statistically "oversold", reversion up expected).
    """
    sma = prices.rolling(window).mean()
    std = prices.rolling(window).std()
    return (prices - sma) / std


def _positions_from_signal(strategy: str, signal: pd.Series) -> pd.Series:
    if strategy == "momentum":
        return (signal > 0).astype(float)
    if strategy == "mean_reversion":
        return (signal < -1.0).astype(float)
    raise ValueError(f"Ukjent strategi: {strategy}")


@dataclass
class Stats:
    cagr: Optional[float]
    volatility_annualized: Optional[float]
    sharpe_ratio: Optional[float]
    max_drawdown: Optional[float]
    win_rate: Optional[float]
    n_trades: int
    time_in_market: float


def _compute_stats(equity: pd.Series, daily_returns: pd.Series, positions: pd.Series) -> Stats:
    if len(equity) < 2 or equity.iloc[0] <= 0:
        return Stats(None, None, None, None, None, 0, 0.0)

    n_days = (equity.index[-1] - equity.index[0]).days
    years = n_days / 365.25 if n_days > 0 else np.nan
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1 if years and years > 0 else None

    vol = float(daily_returns.std() * np.sqrt(TRADING_DAYS_PER_YEAR)) if daily_returns.std() else None
    mean_ann_return = float(daily_returns.mean() * TRADING_DAYS_PER_YEAR)
    sharpe = mean_ann_return / vol if vol else None

    running_max = equity.cummax()
    drawdown = equity / running_max - 1
    max_drawdown = float(drawdown.min())

    in_market_returns = daily_returns[positions.shift(0) != 0]
    win_rate = float((in_market_returns > 0).mean()) if len(in_market_returns) > 0 else None

    n_trades = int((positions.diff().fillna(0) != 0).sum())
    time_in_market = float((positions != 0).mean())

    return Stats(
        cagr=cagr,
        volatility_annualized=vol,
        sharpe_ratio=sharpe,
        max_drawdown=max_drawdown,
        win_rate=win_rate,
        n_trades=n_trades,
        time_in_market=time_in_market,
    )


def run_backtest(
    points: list[dict],
    strategy: str,
    lookback: int = 252,
    skip: int = 21,
    zscore_window: int = 20,
) -> dict:
    prices = _to_series(points)
    if len(prices) < max(lookback, zscore_window) + 30:
        raise ValueError(
            "Ikke nok historiske datapunkter til å kjøre backtest med valgte parametre."
        )

    if strategy == "momentum":
        signal = momentum_signal(prices, lookback=lookback, skip=skip)
    elif strategy == "mean_reversion":
        signal = mean_reversion_zscore(prices, window=zscore_window)
    else:
        raise ValueError(f"Ukjent strategi: {strategy}")

    daily_returns = prices.pct_change()

    raw_positions = _positions_from_signal(strategy, signal)
    # Decision made on day t's close is only actionable starting day t+1.
    positions = raw_positions.shift(1).fillna(0)

    strategy_returns = (positions * daily_returns).fillna(0)
    buy_hold_returns = daily_returns.fillna(0)

    valid = signal.notna()
    strategy_returns = strategy_returns[valid]
    buy_hold_returns = buy_hold_returns[valid]
    positions = positions[valid]
    signal = signal[valid]

    equity_strategy = (1 + strategy_returns).cumprod()
    equity_buy_hold = (1 + buy_hold_returns).cumprod()

    strategy_stats = _compute_stats(equity_strategy, strategy_returns, positions)
    buy_hold_stats = _compute_stats(
        equity_buy_hold, buy_hold_returns, pd.Series(1.0, index=buy_hold_returns.index)
    )

    return {
        "dates": [d.strftime("%Y-%m-%d") for d in equity_strategy.index],
        "equity_curve_strategy": equity_strategy.round(6).tolist(),
        "equity_curve_buy_hold": equity_buy_hold.round(6).tolist(),
        "signal_series": signal.round(6).tolist(),
        "strategy_stats": strategy_stats,
        "buy_hold_stats": buy_hold_stats,
    }
