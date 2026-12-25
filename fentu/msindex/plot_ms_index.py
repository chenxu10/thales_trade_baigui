'''Interactive MS Index chart.

Run with no arguments to open the window; move the mouse over the line to
see the year and value, and look for the red bands marking calendar years
with a >=20% two-month S&P 500 loss.  Use ``--no-show`` to save the PNG only.

uv run python -m fentu.msindex.plot_ms_index
'''

import argparse
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MultipleLocator

from .market_losses import (
    DEFAULT_LOSS_THRESHOLD,
    DEFAULT_LOOKBACK_MONTHS,
    DEFAULT_MARKET_INDEX,
    DEFAULT_MARKET_LABEL,
    fetch_market_closes,
    two_month_loss_years,
)
from .ms_index import (
    MSIndexPoint,
    WORKBOOK_PATH,
    load_ms_index,
    quartile_levels,
)

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[2] / "figures" / "ms_index_max_quartiles.png"
)
MARKET_LABELS = {"^GSPC": DEFAULT_MARKET_LABEL, "^IXIC": "Nasdaq Composite"}


def _format_current_value(point: MSIndexPoint) -> str:
    day = point.date
    return (
        f"On {day.strftime('%A %B')} {day.day}, {day.year} "
        f"the MS Index was at {point.scaled:.2f}"
    )


def _style_axes(ax, points: Sequence[MSIndexPoint]) -> None:
    ax.set_title(
        "Mises Stationarity Index",
        loc="left",
        fontsize=20,
        fontweight="semibold",
        pad=30,
    )
    ax.text(
        0.0,
        1.015,
        _format_current_value(points[-1]),
        transform=ax.transAxes,
        fontsize=9.5,
        color="#555555",
    )
    ax.set_xlabel("Year")
    ax.set_ylabel("Scaled MS Index")
    ax.set_ylim(bottom=0, top=max(point.scaled for point in points) * 1.06)
    ax.yaxis.set_major_locator(MultipleLocator(0.5))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4, maxticks=8))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="both", labelsize=9, colors="#333333")


def _loss_year_groups(years: Sequence[int]) -> List[List[int]]:
    """Group consecutive loss years into labelled ranges."""
    groups: List[List[int]] = []
    for year in sorted(set(years)):
        if groups and year == groups[-1][-1] + 1:
            groups[-1].append(year)
        else:
            groups.append([year])
    return groups


def _highlight_loss_years(
    ax,
    points: Sequence[MSIndexPoint],
    loss_years: Sequence[int],
    market_label: str,
    loss_threshold: float,
    lookback_months: int,
) -> None:
    """Shade loss calendar years and add compact year-range labels."""
    first, last = points[0].date, points[-1].date
    years = [year for year in loss_years if first.year <= year <= last.year]
    if not years:
        return

    for year in years:
        start = max(date(year, 1, 1), first)
        end = min(date(year + 1, 1, 1), last)
        ax.axvspan(start, end, color="#b22222", alpha=0.09, linewidth=0, zorder=0)

    loss_points = [point for point in points if point.date.year in set(years)]
    ax.scatter(
        [point.date for point in loss_points],
        [point.scaled for point in loss_points],
        s=14,
        color="#b22222",
        zorder=4,
    )

    for group in _loss_year_groups(years):
        start = max(date(group[0], 1, 1), first)
        end = min(date(group[-1] + 1, 1, 1), last)
        midpoint = start + (end - start) / 2
        label = f"{group[0]}" if len(group) == 1 else f"{group[0]}\u2013{group[-1]}"
        ax.text(
            midpoint,
            0.02,
            label,
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="bottom",
            fontsize=7,
            rotation=90,
            color="#8b0000",
            zorder=5,
            bbox=dict(
                boxstyle="round,pad=0.2",
                facecolor="white",
                edgecolor="none",
                alpha=0.75,
            ),
        )

    ax.text(
        0.01,
        0.97,
        f"Red bands = calendar years with a \u2265{loss_threshold:.0%} "
        f"{lookback_months}-month {market_label} loss",
        transform=ax.transAxes,
        va="top",
        ha="left",
        fontsize=8.5,
        color="#8b0000",
        zorder=5,
        bbox=dict(
            boxstyle="round,pad=0.25",
            facecolor="white",
            edgecolor="none",
            alpha=0.7,
        ),
    )


def _attach_year_hover(fig, ax, points: Sequence[MSIndexPoint]):
    """Update a tooltip with the nearest MS Index point on mouse movement."""
    dates = [point.date for point in points]
    values = [point.scaled for point in points]
    x_nums = np.array([mdates.date2num(day) for day in dates])
    hover = ax.annotate(
        "",
        xy=(x_nums[0], values[0]),
        xytext=(12, 12),
        textcoords="offset points",
        fontsize=9,
        zorder=10,
        visible=False,
        bbox=dict(
            boxstyle="round,pad=0.3",
            facecolor="white",
            edgecolor="0.55",
            alpha=0.95,
        ),
    )
    marker, = ax.plot(
        [], [], "o", color="steelblue", markersize=5, zorder=6, visible=False
    )

    def on_move(event) -> None:
        if event.inaxes is not ax or event.xdata is None:
            if hover.get_visible():
                hover.set_visible(False)
                marker.set_visible(False)
                fig.canvas.draw_idle()
            return
        index = int(np.abs(x_nums - event.xdata).argmin())
        point = points[index]
        hover.xy = (x_nums[index], values[index])
        hover.set_text(f"{point.date.year}\nScaled MS Index: {point.scaled:.2f}")
        hover.set_visible(True)
        marker.set_visible(True)
        marker.set_data([x_nums[index]], [values[index]])
        if event.xdata > (x_nums[0] + x_nums[-1]) / 2:
            hover.set_ha("right")
            hover.set_position((-12, 12))
        else:
            hover.set_ha("left")
            hover.set_position((12, 12))
        fig.canvas.draw_idle()

    fig.canvas.mpl_connect("motion_notify_event", on_move)
    return hover


def build_ms_index_figure(
    points: Sequence[MSIndexPoint],
    loss_years: Sequence[int] = (),
    market_label: str = DEFAULT_MARKET_LABEL,
    loss_threshold: float = DEFAULT_LOSS_THRESHOLD,
    lookback_months: int = DEFAULT_LOOKBACK_MONTHS,
):
    if not points:
        raise ValueError("at least one MS index point is required")

    dates = [point.date for point in points]
    values = [point.scaled for point in points]
    fig, ax = plt.subplots(figsize=(9, 5.8), dpi=120)
    ax.plot(dates, values, color="steelblue", linewidth=1.6, label="Scaled MS Index")
    _highlight_loss_years(
        ax, points, loss_years, market_label, loss_threshold, lookback_months
    )

    for label, level in zip(("Q1", "Q2", "Q3"), quartile_levels(values)):
        ax.axhline(level, color="#8a8a8a", linewidth=0.8, label=label)
        ax.text(
            1.01,
            level,
            f"{label} {level:.2f}",
            transform=ax.get_yaxis_transform(),
            va="center",
            fontsize=8,
            color="#666666",
        )

    _style_axes(ax, points)
    fig.autofmt_xdate()
    _attach_year_hover(fig, ax, points)
    return fig, ax


def plot_ms_index(
    points: Sequence[MSIndexPoint],
    output_path: Path = DEFAULT_OUTPUT,
    show: bool = False,
    loss_years: Sequence[int] = (),
    market_label: str = DEFAULT_MARKET_LABEL,
    loss_threshold: float = DEFAULT_LOSS_THRESHOLD,
    lookback_months: int = DEFAULT_LOOKBACK_MONTHS,
) -> Path:
    fig, _ = build_ms_index_figure(
        points,
        loss_years=loss_years,
        market_label=market_label,
        loss_threshold=loss_threshold,
        lookback_months=lookback_months,
    )
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160, bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    else:
        plt.close(fig)
    return output


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Plot the scaled MS index")
    parser.add_argument("--workbook", type=Path, default=WORKBOOK_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--show",
        dest="show",
        action="store_true",
        default=True,
        help="open the interactive window (default)",
    )
    parser.add_argument(
        "--no-show",
        dest="show",
        action="store_false",
        help="save the PNG and exit without opening a window",
    )
    parser.add_argument(
        "--market",
        default=DEFAULT_MARKET_INDEX,
        help="market index for loss-year highlights (default: ^GSPC)",
    )
    parser.add_argument(
        "--lookback-months",
        type=int,
        default=DEFAULT_LOOKBACK_MONTHS,
        help="loss window in calendar months (default: 2)",
    )
    parser.add_argument(
        "--loss-threshold",
        type=float,
        default=DEFAULT_LOSS_THRESHOLD,
        help="loss threshold as a fraction (default: 0.20 = 20%%)",
    )
    args = parser.parse_args(argv)

    points = load_ms_index(args.workbook)
    loss_years: List[int] = []
    try:
        closes = fetch_market_closes(args.market)
        loss_years = two_month_loss_years(
            closes, args.lookback_months, args.loss_threshold
        )
    except Exception as exc:  # a data hiccup should not hide the main chart
        print(f"Could not fetch {args.market} history: {exc}")
        print("Continuing without market-loss highlights.")

    if loss_years:
        print(
            f"Market-loss years ({args.market}): "
            + ", ".join(str(year) for year in loss_years)
        )
    output = plot_ms_index(
        points,
        args.output,
        args.show,
        loss_years=loss_years,
        market_label=MARKET_LABELS.get(args.market.upper(), args.market),
        loss_threshold=args.loss_threshold,
        lookback_months=args.lookback_months,
    )
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
