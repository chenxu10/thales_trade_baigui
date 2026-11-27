"""
Butterfly timing gate: "Is 10-day realized at or below implied?"

A butterfly is only worth launching when the volatility the market is charging
(implied) is at least as large as the volatility that has actually been
realizing over the last 10 trading days. 

The implied leg is the index's ~30-day implied volatility (^VXN for QQQ, ^VIX
as the fallback); the realized leg is deliberately the last 10 trading days,
because a 10-day window is the launch horizon this gate was asked to answer.
"""

from dataclasses import dataclass

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REALIZED_WINDOW = 10          # trading days
TRADING_DAYS_PER_YEAR = 252

# Yahoo quotes VIX/VXN in vol points (18.0), not decimals (0.18).
VOL_POINTS_TO_DECIMAL = 0.01
DEFAULT_IMPLIED_TICKER = "^VIX"
# ^VXN is the Nasdaq-100 implied-vol index, the one that prices QQQ options.
IMPLIED_TICKER_BY_UNDERLYING = {"QQQ": "^VXN"}


def gate_question(window=REALIZED_WINDOW):
    """The question this whole module answers, asked exactly once."""
    return f"Is {window}-day realized at or below implied?"


def implied_ticker_for(ticker):
    """Which index's implied volatility stands in for `ticker`'s own options.

    QQQ gets ^VXN. Anything else gets ^VIX, which is the honest fallback for
    broad-market names but a coarse proxy for single stocks.
    """
    return IMPLIED_TICKER_BY_UNDERLYING.get(ticker.upper(), DEFAULT_IMPLIED_TICKER)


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


def evaluate_gate(returns, implied_points, window=REALIZED_WINDOW):
    """The gate as of the last date both series share, or None if too short."""
    aligned = align_returns_with_implied(returns, implied_points)
    if len(aligned) <= window:
        return None
    return VolatilityGate(
        as_of=aligned.index[-1],
        realized=annualized_realized_vol(aligned["ret"], window=window),
        implied=float(aligned["implied"].iloc[-1]),
        window=window,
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
    """Annualized population std of the last `window` daily log returns.

    MAD is the headline vol elsewhere in this codebase, but implied volatility
    is quoted as a standard deviation, so the comparison has to be like for
    like: std, annualized by sqrt(trading days).
    """
    recent = returns.dropna().tail(window)
    if len(recent) < 2:
        raise ValueError(
            f"Need at least 2 returns to measure volatility, got {len(recent)}")
    return float(recent.std(ddof=0) * np.sqrt(TRADING_DAYS_PER_YEAR))


def rolling_annualized_realized_vol(returns, window=REALIZED_WINDOW):
    """The same measure at every date, NaN until `window` returns exist."""
    return returns.rolling(window).std(ddof=0) * np.sqrt(TRADING_DAYS_PER_YEAR)


# ---------------------------------------------------------------------------
# Chart — presentation only, never fetches.
# ---------------------------------------------------------------------------


class RealizedVsImpliedChart:
    """Draws the gate: realized vs implied, with the good/bad stretches shaded.

    `plot()` returns the figure and leaves `self.gate` set to the verdict (or
    None when the implied series is missing). It deliberately does NOT call
    `plt.show()`: `see_change` opens this figure and then lets its existing
    `visualize_percentage_change` show every open figure at once.
    """

    GOOD_COLOR = "#2e7d32"
    BAD_COLOR = "#c62828"

    LOOKBACK = 126  # trading days drawn: about six months of history

    def __init__(self, instrument, implied_label="VIX"):
        self.instrument = instrument
        self.implied_label = implied_label
        self.gate = None

    def plot(self, returns, implied_points):
        fig = plt.figure(figsize=(12, 7.5))
        gs = fig.add_gridspec(2, 1, height_ratios=[3, 1], hspace=0.3)
        ax = fig.add_subplot(gs[0])
        ax_spread = fig.add_subplot(gs[1], sharex=ax)
        fig.suptitle(self.headline_title())

        self.gate = evaluate_gate(returns, implied_points)
        if self.gate is None:
            self._show_unavailable(ax)
            ax_spread.set_visible(False)
            return fig

        realized, implied = self._recent_series(returns, implied_points)
        self._plot_levels(ax, realized, implied)
        self._plot_spread(ax_spread, realized, implied)
        self._plot_banner(ax)
        return fig

    # --- pieces -------------------------------------------------------------

    def headline_title(self):
        return f"{self.instrument} — {gate_question()}"

    def _recent_series(self, returns, implied_points):
        """Realized/implied over the plotted lookback, both annualized decimals."""
        aligned = align_returns_with_implied(returns, implied_points).tail(self.LOOKBACK)
        realized = rolling_annualized_realized_vol(aligned["ret"]).dropna()
        implied = aligned["implied"].reindex(realized.index)
        return realized, implied

    def _plot_levels(self, ax, realized, implied):
        ax.plot(realized.index, realized * 100, color="tab:blue", lw=1.6,
                label=f"{REALIZED_WINDOW}-day realized (annualized)")
        ax.plot(implied.index, implied * 100, color="tab:orange", lw=1.6,
                label=f"implied ({self.implied_label})")
        self._shade_good_and_bad(ax, realized, implied)
        ax.set_ylabel("Annualized volatility (%)")
        self._add_top_headroom(ax)  # so the verdict box never sits on the data
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right")

    def _add_top_headroom(self, ax):
        low, high = ax.get_ylim()
        ax.set_ylim(low, high + 0.22 * (high - low))

    def _shade_good_and_bad(self, ax, realized, implied):
        """Green where realized <= implied (launch), red where it is above."""
        good = realized <= implied
        for mask, color in ((good, self.GOOD_COLOR), (~good, self.BAD_COLOR)):
            ax.fill_between(realized.index, realized * 100, implied * 100,
                            where=mask, interpolate=True, color=color,
                            alpha=0.18, linewidth=0)

    def _plot_spread(self, ax, realized, implied):
        spread = (realized - implied) * 100
        colors = [self.GOOD_COLOR if value <= 0 else self.BAD_COLOR
                  for value in spread]
        ax.bar(spread.index, spread.values, color=colors, alpha=0.6, width=1.0)
        ax.axhline(0, color="black", lw=0.8)
        ax.set_ylabel("Spread (vol pts)")
        ax.grid(True, alpha=0.3)

    def _plot_banner(self, ax):
        gate = self.gate
        color = self.GOOD_COLOR if gate.is_good_time else self.BAD_COLOR
        # Two short lines: the long single-line headline runs out of the axes.
        ax.text(
            0.01, 0.97, f"{gate.verdict()}\n{gate.consequence}",
            transform=ax.transAxes, ha="left", va="top", fontsize=10,
            color=color, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white",
                      edgecolor=color, alpha=0.9),
        )

    def _show_unavailable(self, ax):
        message = (f"Implied volatility unavailable ({self.implied_label}).\n"
                   f"Cannot answer: {self.headline_title()}")
        ax.text(0.5, 0.5, message, ha="center", va="center",
                transform=ax.transAxes)
        ax.set_axis_off()


def show_butterfly_gate(ticker, repository):
    """Fetch, decide, print the verdict, and open the gate figure.

    `repository` is any ReturnsRepository-shaped object (`get_returns(ticker, 1)`
    and `get_index_prices(instrument)`); the CLI passes the real one and tests
    pass a fake. Returns the gate, or None when the implied index is missing.
    """
    implied_ticker = implied_ticker_for(ticker)
    returns = repository.get_returns(ticker, 1)
    implied_points = _fetch_implied_points(repository, implied_ticker)

    chart = RealizedVsImpliedChart(
        instrument=ticker.upper(),
        implied_label=implied_ticker.lstrip("^"),
    )
    chart.plot(returns, implied_points)
    _print_gate(ticker.upper(), implied_ticker, chart.gate)
    return chart.gate


def _fetch_implied_points(repository, implied_ticker):
    """Implied index closes, or an empty series when the fetch hiccups.

    A network failure must degrade to "unavailable" in the chart and on the
    terminal, never to a traceback: this runs from a daily terminal command.
    """
    try:
        return repository.get_index_prices(implied_ticker)
    except Exception:
        return pd.Series(dtype=float)


def _print_gate(ticker, implied_ticker, gate):
    if gate is None:
        print(f"{ticker}  implied proxy {implied_ticker} unavailable — "
              f"cannot answer the butterfly question")
        return
    print(f"{ticker}  as of {gate.as_of:%Y-%m-%d}  implied proxy {implied_ticker}")
    print(gate.headline())
