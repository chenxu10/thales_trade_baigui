from datetime import date
from math import sqrt

import matplotlib

matplotlib.use("Agg")
import pytest

from fentu.msindex.ms_index import (
    MSIndexPoint,
    load_ms_index,
    quartile_levels,
    running_geometric_mean,
    scale_ms_index,
)
from fentu.msindex.plot_ms_index import build_ms_index_figure, plot_ms_index


def _sample_points():
    return [
        MSIndexPoint(date(2000, 1, 1), 10.0, 1.0),
        MSIndexPoint(date(2001, 1, 1), 15.0, 1.5),
        MSIndexPoint(date(2002, 1, 1), 7.5, 0.75),
    ]


def test_running_geometric_mean_includes_the_current_observation():
    means = running_geometric_mean([1.0, 2.0, 1.0])

    assert means == pytest.approx([1.0, sqrt(2.0), 2.0 ** (1.0 / 3.0)])
    assert scale_ms_index([1.0, 2.0, 1.0]) == pytest.approx(
        [1.0, sqrt(2.0), 1.0 / 2.0 ** (1.0 / 3.0)]
    )


def test_geometric_scaling_cancels_a_constant_multiplicative_bias():
    values = [1.0, 1.2, 0.9]

    assert scale_ms_index([10.0 * value for value in values]) == pytest.approx(
        scale_ms_index(values)
    )


def test_geometric_scaling_has_no_lookahead():
    history = scale_ms_index([1.0, 1.2, 0.9])
    with_later_data = scale_ms_index([1.0, 1.2, 0.9, 10.0])

    assert with_later_data[:3] == pytest.approx(history)


def test_workbook_scaled_column_matches_running_geometric_mean():
    points = load_ms_index()

    assert len(points) == 127
    assert points[0].date == date(1900, 1, 1)
    assert points[-1].date == date(2026, 12, 18)
    assert [point.scaled for point in points] == pytest.approx(
        scale_ms_index([point.raw for point in points])
    )


def test_quartile_levels_use_inclusive_linear_interpolation():
    assert quartile_levels([1.0, 2.0, 3.0, 4.0]) == pytest.approx(
        (1.75, 2.5, 3.25)
    )


def test_figure_plots_scaled_series_with_quartile_lines():
    fig, ax = build_ms_index_figure(_sample_points())

    lines = {line.get_label(): line for line in ax.get_lines()}
    assert lines["Scaled MS Index"].get_ydata() == pytest.approx([1.0, 1.5, 0.75])
    assert lines["Q1"].get_ydata() == pytest.approx([0.875, 0.875])
    assert lines["Q2"].get_ydata() == pytest.approx([1.0, 1.0])
    assert lines["Q3"].get_ydata() == pytest.approx([1.25, 1.25])
    assert ax.get_title(loc="left") == "Mises Stationarity Index"
    assert any("0.75" in text.get_text() for text in ax.texts)

    fig.canvas.draw()
    fig.canvas.flush_events()


def test_plot_script_writes_a_png(tmp_path):
    output = tmp_path / "msindex.png"

    assert plot_ms_index(_sample_points(), output) == output
    assert output.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
