"""Market-loss-year detection for the MS Index chart.

The MS Index is an annual series.  To mark crash years we need daily prices:
a two-calendar-month window cannot be recovered from year-end observations.
The default market is the S&P 500; ``^IXIC`` is a useful alternative for
dot-com-era Nasdaq declines.
"""

from __future__ import annotations

from typing import List

import pandas as pd

DEFAULT_MARKET_INDEX = "^GSPC"
DEFAULT_MARKET_LABEL = "S&P 500"
DEFAULT_LOSS_THRESHOLD = 0.20
DEFAULT_LOOKBACK_MONTHS = 2


def two_month_loss_years(
    closes: pd.Series,
    lookback_months: int = DEFAULT_LOOKBACK_MONTHS,
    threshold: float = DEFAULT_LOSS_THRESHOLD,
) -> List[int]:
    """Calendar years containing a ``threshold`` loss over ``lookback_months``.

    Each daily close is compared with the latest close at or before the same
    day ``lookback_months`` earlier.  Returns sorted, unique calendar years.
    """
    closes = closes.dropna()
    if closes.empty:
        return []
    if lookback_months < 1:
        raise ValueError("lookback_months must be at least 1")
    if not 0 < threshold < 1:
        raise ValueError("threshold must be between 0 and 1")
    prior = pd.Series(
        [closes.asof(day - pd.DateOffset(months=lookback_months))
         for day in closes.index],
        index=closes.index,
    )
    returns = closes / prior - 1.0
    return sorted({day.year for day, loss in (returns <= -threshold).items() if loss})


def fetch_market_closes(
    market_index: str = DEFAULT_MARKET_INDEX,
) -> pd.Series:
    """Daily closes for ``market_index``; the only network-touching function."""
    import yfinance as yf

    history = yf.Ticker(market_index).history(
        period="max", interval="1d", auto_adjust=True
    )
    if history.empty or "Close" not in history:
        raise RuntimeError(f"no daily price history for {market_index}")
    return history["Close"].dropna()
