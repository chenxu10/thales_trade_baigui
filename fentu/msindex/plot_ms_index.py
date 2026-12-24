'''
uv run python -m fentu.msindex.plot_ms_index
'''

import argparse
from pathlib import Path
from typing import List, Optional, Sequence

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

from .ms_index import (
    MSIndexPoint,
    WORKBOOK_PATH,
    load_ms_index,
    quartile_levels,
)

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[2] / "figures" / "ms_index_max_quartiles.png"
)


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


def build_ms_index_figure(points: Sequence[MSIndexPoint]):
    if not points:
        raise ValueError("at least one MS index point is required")

    dates = [point.date for point in points]
    values = [point.scaled for point in points]
    fig, ax = plt.subplots(figsize=(9, 5.8), dpi=120)
    ax.plot(dates, values, color="steelblue", linewidth=1.6, label="Scaled MS Index")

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
    return fig, ax


def plot_ms_index(
    points: Sequence[MSIndexPoint],
    output_path: Path = DEFAULT_OUTPUT,
    show: bool = False,
) -> Path:
    fig, _ = build_ms_index_figure(points)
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
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args(argv)

    points = load_ms_index(args.workbook)
    output = plot_ms_index(points, args.output, args.show)
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
