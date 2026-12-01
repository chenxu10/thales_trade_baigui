"""
Rendering and the terminal presenter for the butterfly timing gate.

Split from `realized_vs_implied.py` on purpose: the verdict, the join and the
report import nothing but numpy/pandas, so a text consumer (morning brief,
orchestrate_daily) never pays for matplotlib. This module owns the figure and
the network fetch that feeds it.
"""

import matplotlib.pyplot as plt
import pandas as pd

from fentu.explatoryservices.realized_vs_implied import (
    REALIZED_WINDOW,
    build_gate_view,
    gate_question,
    implied_ticker_for,
    report_gate,
)


# ---------------------------------------------------------------------------
# Chart — presentation only, never fetches.
# ---------------------------------------------------------------------------


class RealizedVsImpliedChart:
    """Draws a `GateView`: realized vs implied, good/bad stretches shaded.

    A pure renderer: it has no verdict of its own and computes no series, so the
    banner and the lines cannot describe different data. It deliberately does
    NOT call `plt.show()`: `see_change` opens this figure and then lets its
    existing `visualize_percentage_change` show every open figure at once.
    """

    GOOD_COLOR = "#2e7d32"
    BAD_COLOR = "#c62828"

    def __init__(self, instrument, implied_label="VIX"):
        self.instrument = instrument
        self.implied_label = implied_label

    def plot(self, view):
        fig = plt.figure(figsize=(12, 7.5))
        gs = fig.add_gridspec(2, 1, height_ratios=[3, 1], hspace=0.3)
        ax = fig.add_subplot(gs[0])
        ax_spread = fig.add_subplot(gs[1], sharex=ax)
        fig.suptitle(self.headline_title())

        if view.gate is None:
            self._show_unavailable(ax)
            ax_spread.set_visible(False)
            return fig

        self._plot_levels(ax, view.realized, view.implied)
        self._plot_spread(ax_spread, view.realized, view.implied)
        self._plot_banner(ax, view.gate)
        return fig

    # --- pieces -------------------------------------------------------------

    def headline_title(self):
        return f"{self.instrument} — {gate_question()}"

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

    def _plot_banner(self, ax, gate):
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


def present_butterfly_gate(ticker, returns, repository):
    """Decide, print the verdict, and open the gate figure.

    `returns` is the ticker's daily log-return series; the caller passes the one
    it already has (see_change hands over `VolatilityFacade.daily_returns`) so
    the gate and the return-distribution chart sample the market exactly once,
    on the same bar. `repository` only supplies the implied index. Returns the
    gate, or None when the instrument has no comparable implied index (a
    leveraged or undeclared ticker) or the index cannot be fetched.

    """
    instrument = ticker.upper()
    implied_ticker = implied_ticker_for(instrument)
    if implied_ticker is None:
        _report_skipped(instrument)
        return None

    implied_points = _fetch_implied_points(repository, implied_ticker)

    view = build_gate_view(returns, implied_points)
    chart = RealizedVsImpliedChart(
        instrument=instrument,
        implied_label=implied_ticker.lstrip("^"),
    )
    chart.plot(view)
    report_gate(instrument, implied_ticker, view.gate)
    return view.gate


def _report_skipped(instrument):
    """One terminal line instead of a meaningless all-red figure."""
    print(f"{instrument}  butterfly gate skipped — no implied index prices this "
          f"instrument's own underlying (leveraged or undeclared ticker)")


def _fetch_implied_points(repository, implied_ticker):
    """Implied index closes, or an empty series when the fetch hiccups.

    A network failure must degrade to "unavailable" in the chart and on the
    terminal, never to a traceback: this runs from a daily terminal command.
    """
    try:
        return repository.get_index_prices(implied_ticker)
    except Exception:
        return pd.Series(dtype=float)
