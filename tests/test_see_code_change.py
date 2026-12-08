"""Tests for the code-change meta-analysis (`see_code_change`).

Story: apply the see_change daily-QQQ pipeline to the repo's own history —
daily net LOC change instead of daily price change — with the same
statistics, the same ranking functions, and ranked tables of the longest
functions split production vs test code. These tests pin the pure parsing,
the period resampling, the facade's statistics/rankings, and the CLI
surface the way tests/test_seechange_cli.py pins see_change's.
"""
import sys
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

import fentu.metaprogramming.see_code_change as scc
from fentu.explatoryservices.volcalculator import PERIOD_RESAMPLE_RULE
from fentu.metaprogramming.function_length_powerlaw import FuncRec

NUMSTAT = """COMMIT abc123 2026-01-01

10\t2\ta.py
-\t-\tb.bin
COMMIT abc124 2026-01-01

5\t0\ta.py
COMMIT abc125 2026-01-03

0\t8\ta.py
3\t1\t{old => new}/c.py
"""


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def test_parse_numstat_reads_commits_counts_binary_and_renames():
    records = scc.parse_numstat(NUMSTAT)
    assert records == [
        ("2026-01-01", 10, 2),
        ("2026-01-01", 0, 0),   # binary "-" counts as zero
        ("2026-01-01", 5, 0),
        ("2026-01-03", 0, 8),
        ("2026-01-03", 3, 1),   # rename paths keep their changed-line counts
    ]


def test_parse_numstat_ignores_text_without_commit_headers():
    assert scc.parse_numstat("random text\n1\t2\tx.py\n") == []


def test_build_daily_net_zero_fills_calendar_days():
    records = [("2026-01-01", 10, 2), ("2026-01-01", 5, 0), ("2026-01-03", 0, 8)]
    net = scc.build_daily_net(records)
    assert list(net.index) == [pd.Timestamp("2026-01-01"),
                               pd.Timestamp("2026-01-02"),
                               pd.Timestamp("2026-01-03")]
    assert list(net.values) == [13.0, 0.0, -8.0]


def test_build_daily_net_of_no_records_is_empty():
    net = scc.build_daily_net([])
    assert net.empty


# ---------------------------------------------------------------------------
# Period resampling (non-overlapping, same discipline as see_change)
# ---------------------------------------------------------------------------

@pytest.fixture
def january_daily():
    idx = pd.date_range("2026-01-01", "2026-01-31", freq="D")
    return pd.Series(np.ones(len(idx)), index=idx)


def test_period_totals_sum_daily_changes_per_calendar_period(january_daily):
    monthly = scc.non_overlapping_period_totals(january_daily, "ME")
    assert len(monthly) == 1
    assert monthly.iloc[0] == 31.0
    weekly = scc.non_overlapping_period_totals(january_daily, "W-FRI")
    assert np.isclose(weekly.sum(), 31.0)


def test_period_totals_daily_passes_through_unchanged(january_daily):
    assert scc.non_overlapping_period_totals(january_daily, None) is january_daily


# ---------------------------------------------------------------------------
# Facade statistics and ranking functions (fake repository seam)
# ---------------------------------------------------------------------------

@pytest.fixture
def daily_series():
    idx = pd.date_range("2026-01-01", "2026-01-10", freq="D")
    return pd.Series([3.0, 0, -2, 0, 10, -1, 0, 4, 0, -5], index=idx)


@pytest.fixture
def facade(daily_series):
    repo = MagicMock()
    repo.daily_net.return_value = daily_series
    return scc.CodeChangeFacade(root="/repo", repository=repo)


def test_daily_changes_are_the_repository_series(facade, daily_series):
    pd.testing.assert_series_equal(facade.daily_changes, daily_series)


def test_period_properties_share_the_repository_fetch(facade):
    assert facade.weekly_changes is not facade.daily_changes
    facade.monthly_changes  # third period, still one git read
    facade._repository.daily_net.assert_called_once_with("/repo")


def test_churn_volatility_is_mad(facade, daily_series):
    expected = (daily_series - daily_series.mean()).abs().mean()
    assert facade.churn_volatility("daily") == expected


def test_four_moments_mirrors_the_qq_panel(facade, daily_series):
    mean, std, mad, skew, kurt, kurt_no_worst = facade.four_moments("daily")
    assert mean == daily_series.mean()
    assert std == daily_series.std()
    assert mad == (daily_series - daily_series.mean()).abs().mean()


def test_find_negative_extreme_days_by_count_most_extreme_first(facade):
    worst = facade.find_negative_extreme_days("daily", k=3)
    assert list(worst.values) == [-5.0, -2.0, -1.0]
    assert [pd.Timestamp(t).date() for t in worst.index] == [
        pd.Timestamp("2026-01-10").date(),
        pd.Timestamp("2026-01-03").date(),
        pd.Timestamp("2026-01-06").date(),
    ]


def test_find_positive_extreme_days_by_count(facade):
    best = facade.find_positive_extreme_days("daily", k=2)
    assert list(best.values) == [10.0, 4.0]


def test_find_extreme_days_by_threshold(facade):
    below = facade.find_negative_extreme_days("daily", threshold=-1)
    assert list(below.values) == [-5.0, -2.0]
    above = facade.find_positive_extreme_days("daily", threshold=3)
    assert list(above.values) == [10.0, 4.0]


def test_find_extreme_days_requires_k_or_threshold(facade):
    with pytest.raises(ValueError):
        facade.find_negative_extreme_days("daily")


def test_date_window_filters_the_daily_series(facade):
    windowed = scc.CodeChangeFacade(
        root="/repo", repository=facade._repository,
        start_date="2026-01-05", end_date="2026-01-08")
    assert list(windowed.daily_changes.index) == [
        pd.Timestamp(f"2026-01-0{d}") for d in range(5, 9)]


def test_commit_days_only_drops_zero_days(facade):
    sessions = scc.CodeChangeFacade(
        root="/repo", repository=facade._repository, commit_days_only=True)
    assert not (sessions.daily_changes == 0).any()


def test_tail_fits_return_alpha_shaped_dicts(facade):
    fits = facade.tail_fits("daily")
    for key in ("alpha", "x_min", "n_tail"):
        assert key in fits["left"]
        assert key in fits["right"]


# ---------------------------------------------------------------------------
# Longest-function rankings (production vs test vs other)
# ---------------------------------------------------------------------------

def _rec(name, file, lines):
    return FuncRec(name=name, file=file, lineno=1, end_lineno=lines,
                   line_count=lines)


def test_partition_by_code_kind_buckets_production_test_other():
    records = [_rec("f_prod", "fentu/x.py", 10),
               _rec("f_test", "tests/test_x.py", 20),
               _rec("g_research", "research/r.py", 15),
               _rec("h_script", "xingjian.py", 7)]
    production, tests, other = scc.partition_by_code_kind(records)
    assert [r.name for r in production] == ["f_prod", "h_script"]
    assert [r.name for r in tests] == ["f_test"]
    assert [r.name for r in other] == ["g_research"]


def test_top_longest_ranks_by_line_count_descending():
    records = [_rec("small", "a.py", 3), _rec("big", "b.py", 40),
               _rec("mid", "c.py", 12)]
    assert [r.name for r in scc.top_longest(records, 2)] == ["big", "mid"]


def test_print_ranking_table_names_locations(capsys):
    records = [_rec("big", "fentu/b.py", 40)]
    scc.print_ranking_table(records, top_k=3)
    out = capsys.readouterr().out
    assert "big" in out
    assert "fentu/b.py:1" in out
    assert "40" in out


def test_print_ranking_table_of_no_records_says_none(capsys):
    scc.print_ranking_table([], top_k=3)
    assert "(none)" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# CLI surface (mirrors tests/test_seechange_cli.py)
# ---------------------------------------------------------------------------

def _ready_facade():
    """A MagicMock facade configured far enough for print_report to run."""
    daily = pd.Series([1.0, -2.0, 3.0],
                      index=pd.date_range("2026-01-01", periods=3))
    facade = MagicMock()
    facade.repo_name = "repo"
    facade.return_periods = {"daily": daily, "weekly": daily,
                             "monthly": daily, "yearly": daily}
    facade.windowed_daily = daily
    facade.churn_volatility.return_value = 1.0
    facade.tail_fits.return_value = {"left": {"alpha": None},
                                     "right": {"alpha": None}}
    facade.find_negative_extreme_days.return_value = pd.Series(
        [-2.0], index=[pd.Timestamp("2026-01-02")])
    facade.find_positive_extreme_days.return_value = pd.Series(
        [3.0], index=[pd.Timestamp("2026-01-03")])
    return facade


def test_usage_names_the_timeframes_from_the_resample_table():
    assert scc.TIMEFRAMES == tuple(PERIOD_RESAMPLE_RULE)
    assert scc.TIMEFRAME_MENU == "daily, weekly, monthly, yearly"


def test_without_timeframe_prints_usage_and_exits_one(capsys):
    code = scc.main([])
    out = capsys.readouterr().out
    assert code == 1
    assert out.startswith("Usage: see_code_change <timeframe> [start_date] [end_date]")


def test_unknown_timeframe_named_lowercased_and_exits_one(capsys):
    code = scc.main(["Bogus"])
    out = capsys.readouterr().out
    assert code == 1
    assert out == ("Unknown timeframe: bogus\n"
                   "Valid options: daily, weekly, monthly, yearly\n")


@pytest.mark.parametrize("timeframe", list(PERIOD_RESAMPLE_RULE))
def test_every_resample_period_runs_report_and_plot(timeframe, tmp_path):
    facade = _ready_facade()
    with patch.object(scc, "CodeChangeFacade", return_value=facade), \
         patch.object(scc, "extract_function_lengths", return_value=[]):
        code = scc.main([timeframe, "--root", str(tmp_path)])

    assert code == 0
    facade.visualize.assert_called_once()


def test_date_window_reaches_the_facade(tmp_path):
    facade = _ready_facade()
    with patch.object(scc, "CodeChangeFacade") as facade_cls, \
         patch.object(scc, "extract_function_lengths", return_value=[]):
        facade_cls.return_value = facade
        code = scc.main(["daily", "2025-03-01", "2025-06-01",
                         "--root", str(tmp_path), "--no-plot"])

    assert code == 0
    facade_cls.assert_called_once_with(root=str(tmp_path),
                                       start_date="2025-03-01",
                                       end_date="2025-06-01",
                                       commit_days_only=False)


def test_main_accepts_argv_list_directly(tmp_path):
    # `main(argv)` is the test seam; sys.argv is only the __main__ fallback.
    facade = _ready_facade()
    with patch.object(scc, "CodeChangeFacade", return_value=facade), \
         patch.object(scc, "extract_function_lengths", return_value=[]):
        code = scc.main(["daily", "--root", str(tmp_path), "--no-plot"])
    assert code == 0

