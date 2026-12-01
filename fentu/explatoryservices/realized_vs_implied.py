"""
Butterfly timing gate: "Is 10-day realized at or below implied?"

A butterfly is only worth launching when the volatility the market is charging
(implied) is at least as large as the volatility that has actually been
realizing over the last 10 trading days. 

The implied leg is read from the index's ~30-day implied volatility. The
realized leg is computed from the ticker's own close prices.

The two legs are only comparable when they price the SAME underlying. That is
why the implied proxy is an explicit declaration, never a fallback: a 3x fund
(TQQQ) realizes roughly three times the index volatility that ^VIX/^VXN quote,
so pairing it with a 1x implied index is a unit mismatch that can only ever
read "realized too hot". Tickers with no declared proxy get no gate.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

REALIZED_WINDOW = 10          # trading days
LOOKBACK = 126                # trading days drawn: about six months
TRADING_DAYS_PER_YEAR = 252

# Yahoo quotes VIX/VXN in vol points (18.0), not decimals (0.18).
VOL_POINTS_TO_DECIMAL = 0.01
# Underlying -> the implied-vol index that prices ITS options. An entry is a
# promise that both legs describe the same underlying; anything absent gets no
# gate rather than a guessed 1x proxy.
IMPLIED_TICKER_BY_UNDERLYING = {
    "QQQ": "^VXN",  # Nasdaq-100 implied vol, the one that prices QQQ options
    "SPY": "^VIX",  # S&P-500 implied vol; SPY tracks that index
}


def gate_question(window=REALIZED_WINDOW):
    """The question this whole module answers, asked exactly once."""
    return f"Is {window}-day realized at or below implied?"


def implied_ticker_for(ticker):
    """Which index's implied volatility stands in for `ticker`'s own options.

    Returns None when no comparable index is declared. There is deliberately no
    catch-all: `^VIX` prices S&P-500 options, so quoting it against IBM's or a
    3x fund's realized volatility would be a unit mismatch dressed up as an
    answer. A missing proxy is reported, not guessed.
    """
    return IMPLIED_TICKER_BY_UNDERLYING.get(ticker.upper())


def align_returns_with_implied(returns, implied_points):
    """Join returns and implied vol on their COMMON trading dates.

    The implied index is often a day staler than the ETF's close, so the last
    row is the last date both series actually have. Quoting the gate as of
    "today" while the implied leg stopped yesterday would be a lie.
    """
    frame = pd.DataFrame({
        "ret": returns,
        "implied": implied_points * VOL_POINTS_TO_DECIMAL,
    })
    return frame.dropna()


def _gate_from_aligned(aligned, window):
    """The verdict from an already-joined frame, or None if too short."""
    if len(aligned) <= window:
        return None
    return VolatilityGate(
        as_of=aligned.index[-1],
        realized=annualized_realized_vol(aligned["ret"], window=window),
        implied=float(aligned["implied"].iloc[-1]),
        window=window,
    )


@dataclass(frozen=True)
class GateView:
    """Everything the gate has to show, built from ONE date alignment.

    `gate` is None when there is not enough history; the two series are then
    empty. Keeping the verdict and the drawn series in one record is what stops
    the banner and the chart from ever describing different data.
    """

    gate: object
    realized: object
    implied: object


def build_gate_view(returns, implied_points, window=REALIZED_WINDOW):
    """Join once, then derive both the verdict and the plotted series."""
    aligned = align_returns_with_implied(returns, implied_points)
    drawn = aligned.tail(LOOKBACK)
    realized = rolling_annualized_realized_vol(drawn["ret"], window).dropna()
    implied = drawn["implied"].reindex(realized.index)
    return GateView(
        gate=_gate_from_aligned(aligned, window),
        realized=realized,
        implied=implied,
    )


@dataclass(frozen=True)
class VolatilityGate:
    """The answer to "is 10-day realized at or below implied?" on one date.

    `realized` and `implied` are annualized decimals (0.18 = 18%), so they can
    be compared to each other and formatted for a human without unit games.
    """

    as_of: object
    realized: float
    implied: float
    window: int

    @property
    def is_good_time(self):
        """A butterfly is worth launching only when realized is not above implied."""
        return self.realized <= self.implied

    @property
    def answer(self):
        return "YES" if self.is_good_time else "NO"

    @property
    def spread(self):
        """Realized minus implied, in annualized decimal terms."""
        return self.realized - self.implied

    def verdict(self):
        """The measurement part of the answer, short enough to put on a chart."""
        comparator = "<=" if self.is_good_time else ">"
        return (f"{self.answer} — {self.window}d realized {self.realized:.1%} "
                f"{comparator} implied {self.implied:.1%}")

    @property
    def consequence(self):
        return ("a good time to launch a butterfly" if self.is_good_time
                else "not a good time to launch a butterfly")

    def headline(self):
        """One line a trader can read without looking at the chart."""
        return f"{gate_question(self.window)}  {self.verdict()}, {self.consequence}"


def annualized_realized_vol(returns, window=REALIZED_WINDOW):
    """Annualized population std of the last `window` daily log returns."""
    recent = returns.dropna().tail(window)
    if len(recent) < 2:
        raise ValueError(
            f"Need at least 2 returns to measure volatility, got {len(recent)}")
    return float(recent.std(ddof=0) * np.sqrt(TRADING_DAYS_PER_YEAR))


def rolling_annualized_realized_vol(returns, window=REALIZED_WINDOW):
    """The same measure at every date, NaN until `window` returns exist."""
    return returns.rolling(window).std(ddof=0) * np.sqrt(TRADING_DAYS_PER_YEAR)


def report_gate(ticker, implied_ticker, gate):
    """Print the terminal verdict. Touches no figure and no network.

    Separated from the drawing so a text consumer (morning brief,
    orchestrate_daily) can report the gate without matplotlib in the process.
    """
    if gate is None:
        print(f"{ticker}  implied proxy {implied_ticker} unavailable — "
              f"cannot answer the butterfly question")
        return
    print(f"{ticker}  as of {gate.as_of:%Y-%m-%d}  implied proxy {implied_ticker}")
    print(gate.headline())
