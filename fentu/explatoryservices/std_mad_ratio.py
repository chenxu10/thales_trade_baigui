"""
STD/MAD rolling ratio report for `see_change daily <ticker>`.

Taleb, *Statistical Consequences of Fat Tails* (2020), §4.4 "Fat Tails, Mean
Deviation and the Rising Norms": for a Gaussian the ratio STD/MAD is
sqrt(pi/2) ≈ 1.25, and it RISES with fat tails — the rolling empirical ratio
is his cut point for fat-tailedness (Figure 4.6, SP500 daily returns over 47
years). Reported as terminal text only: no matplotlib, no network, mirroring
``realized_vs_implied.report_gate``.

Both measures are centered around the sample mean (the book's convention,
footnoted in §4.4.3). STD is the population standard deviation and MAD the
mean absolute deviation of the same window, so the ratio is the same
quantity Taleb plots.
"""

import numpy as np
import pandas as pd

ROLLING_WINDOW = 63  # trading days ≈ one quarter
GAUSSIAN_BENCHMARK = np.sqrt(np.pi / 2)  # STD/MAD for a Gaussian ≈ 1.253


def rolling_std_mad_ratio(returns, window=ROLLING_WINDOW):
    """STD/MAD at every date, NaN until `window` returns exist.

    STD is the window's population standard deviation (rolling std with
    ddof=0); MAD is the window's mean absolute deviation around the window's
    own mean. Pre-centering the whole series would leave NaN inside the first
    window, so each measure is computed per window from raw returns.
    """
    std = returns.rolling(window).std(ddof=0)
    mad = returns.rolling(window).apply(
        lambda values: np.abs(values - values.mean()).mean(), raw=True)
    return std / mad


def current_ratio(returns, window=ROLLING_WINDOW):
    """(as_of, ratio) of the latest full window; (None, None) if too short."""
    ratios = rolling_std_mad_ratio(returns, window).dropna()
    if ratios.empty:
        return None, None
    return ratios.index[-1], float(ratios.iloc[-1])


def report_std_mad_ratio(ticker, returns, window=ROLLING_WINDOW):
    """Print the terminal statistic. Touches no figure and no network."""
    as_of, ratio = current_ratio(returns, window)
    if ratio is None:
        print(f"{ticker}  STD/MAD ratio unavailable — need {window} daily returns")
        return
    print(f"{ticker}  as of {as_of:%Y-%m-%d}  {window}d rolling STD/MAD ratio "
          f"{ratio:.2f}")
    print(f"      Gaussian benchmark {GAUSSIAN_BENCHMARK:.2f} "
          f"— ratio above it = fat tails (Taleb SCFT §4.4)")
