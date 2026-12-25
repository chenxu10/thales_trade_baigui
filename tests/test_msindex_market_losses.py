from datetime import date

import matplotlib

matplotlib.use("Agg")
import pandas as pd
from matplotlib.backend_bases import MouseEvent
from matplotlib.dates import date2num

from fentu.msindex.market_losses import two_month_loss_years
from fentu.msindex.ms_index import MSIndexPoint
from fentu.msindex.plot_ms_index import build_ms_index_figure


def _sample_points():
    return [
        MSIndexPoint(date(2000, 1, 1), 10.0, 1.0),
        MSIndexPoint(date(2001, 1, 1), 15.0, 1.5),
        MSIndexPoint(date(2002, 1, 1), 7.5, 0.75),
    ]


def test_two_month_loss_years_marks_the_year_of_a_twenty_percent_drop():
    dates = pd.bdate_range("2008-01-02", periods=130)
    closes = pd.Series(100.0, index=dates)
    closes.iloc[80] = 75.0

    assert two_month_loss_years(closes) == [2008]


def test_two_month_loss_years_ignores_flat_or_small_declines():
    closes = pd.Series(
        [100.0, 99.0, 98.0, 97.0],
        index=pd.bdate_range("2008-01-02", periods=4),
    )

    assert two_month_loss_years(closes) == []


def test_figure_marks_loss_years_and_labels_them():
    fig, ax = build_ms_index_figure(_sample_points(), loss_years=(2001,))

    assert len(ax.patches) == 1
    assert len(ax.collections) == 1
    assert any("2001" in text.get_text() for text in ax.texts)


def test_hover_shows_the_exact_year_and_value():
    fig, ax = build_ms_index_figure(_sample_points())
    fig.canvas.draw()
    x, y = ax.transData.transform(
        (date2num(date(2001, 1, 1)), 1.5)
    )
    event = MouseEvent("motion_notify_event", fig.canvas, x, y)
    fig.canvas.callbacks.process("motion_notify_event", event)

    assert any(
        "2001" in text.get_text() and "Scaled MS Index: 1.50" in text.get_text()
        for text in ax.texts
    )
