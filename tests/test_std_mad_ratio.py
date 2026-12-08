"""
STD/MAD rolling ratio report for `see_change daily <ticker>`.

Story: as a trader, when I call `see_change daily QQQ` I want the empirical
rolling STD/MAD ratio reported alongside the chart. Taleb, *Statistical
Consequences of Fat Tails* (2020), §4.4: for a Gaussian the ratio is
sqrt(pi/2) ≈ 1.25 and it RISES with fat tails, so the rolling ratio is the
cut point for fat-tailedness (his Figure 4.6, SP500 over 47 years).

Test list (Kent: written before the first test, kept visible):

1. rolling_std_mad_ratio is NaN until `window` returns exist, then equals the
   hand-computed ratio on known data (nine 0s + one 1 -> 5/3)
2. alternating +/-move series: STD == MAD, so the ratio is exactly 1.0
3. the ratio centers around the SAMPLE MEAN, not zero — a rising series
   distinguishes the two (1.1785 vs 0.4714)
4. current_ratio returns (as_of, ratio) of the latest full window and
   (None, None) when the history is too short
5. report prints the ticker, the window, the ratio to two decimals, and the
   Gaussian benchmark — and creates no matplotlib figures
6. report degrades to "unavailable" instead of raising when the history is
   shorter than the window
7. wiring: `see_change daily TICKER` reports the ratio once, reusing the
   facade's daily_returns series; a non-daily timeframe does not
"""
import matplotlib
matplotlib.use("Agg")  # headless rendering for tests
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from fentu.explatoryservices.std_mad_ratio import (
    GAUSSIAN_BENCHMARK,
    current_ratio,
    report_std_mad_ratio,
    rolling_std_mad_ratio,
)


def _dates(periods, start="2026-01-01"):
    return pd.bdate_range(start, periods=periods)


def _one_big_move(periods=10):
    """Taleb's scaled example: calm 0s then one big move. Ratio = 5/3."""
    return pd.Series([0.0] * (periods - 1) + [1.0], index=_dates(periods))


class TestRollingStdMadRatio:
    def test_is_nan_until_window_full_then_matches_hand_computed_ratio(self):
        returns = _one_big_move(10)

        ratios = rolling_std_mad_ratio(returns, window=10)

        # mean 0.1 -> deviations: nine -0.1 and one +0.9.
        # MAD = (9 * 0.1 + 0.9) / 10 = 0.18; STD = sqrt(0.9 / 10) = 0.3.
        assert ratios.iloc[:9].isna().all()
        assert ratios.iloc[-1] == pytest.approx(5 / 3)

    def test_alternating_series_has_std_equal_to_mad(self):
        returns = pd.Series([0.01, -0.01] * 5, index=_dates(10))

        ratios = rolling_std_mad_ratio(returns, window=10)

        assert ratios.iloc[-1] == pytest.approx(1.0)

    def test_centers_around_the_sample_mean_not_zero(self):
        rising = pd.Series([0.01, 0.02, 0.03, 0.04, 0.05], index=_dates(5))

        ratio = rolling_std_mad_ratio(rising, window=5).iloc[-1]

        # mean 0.03 -> MAD = 0.012, STD = sqrt(0.0002) ≈ 0.014142.
        assert ratio == pytest.approx(np.sqrt(0.0002) / 0.012)
        # Centering around zero would give MAD = 0.03 -> ratio ≈ 0.4714.
        assert ratio != pytest.approx(0.4714)


class TestCurrentRatio:
    def test_returns_the_as_of_date_and_the_latest_ratio(self):
        returns = _one_big_move(10)

        as_of, ratio = current_ratio(returns, window=10)

        assert as_of == returns.index[-1]
        assert ratio == pytest.approx(5 / 3)

    def test_too_short_history_returns_none_none(self):
        assert current_ratio(_one_big_move(9), window=10) == (None, None)


class TestReport:
    def test_prints_ticker_window_ratio_and_gaussian_benchmark(self, capsys):
        figures_before = plt.get_fignums()

        report_std_mad_ratio("QQQ", _one_big_move(10), window=10)

        printed = capsys.readouterr().out
        assert "QQQ" in printed
        assert "10d rolling STD/MAD ratio" in printed
        assert "1.67" in printed
        assert f"{GAUSSIAN_BENCHMARK:.2f}" in printed and "1.25" in printed
        assert plt.get_fignums() == figures_before

    def test_short_history_is_reported_unavailable_not_raised(self, capsys):
        report_std_mad_ratio("QQQ", _one_big_move(5), window=10)

        assert "unavailable" in capsys.readouterr().out.lower()


class TestSeeChangeWiring:
    """`see_change daily TICKER` must report the ratio; other timeframes must not."""

    def _run(self, argv):
        import sys
        from unittest.mock import MagicMock, patch
        import fentu.explatoryservices.seechange as seechange

        gate = MagicMock(name="present_butterfly_gate")
        report = MagicMock(name="report_std_mad_ratio")
        facade = MagicMock(name="VolatilityFacade")
        with patch.object(seechange, "VolatilityFacade", return_value=facade), \
             patch.object(seechange, "ReturnsRepository"), \
             patch.object(seechange, "present_butterfly_gate", gate), \
             patch.object(seechange, "report_std_mad_ratio", report), \
             patch.object(sys, "argv", ["see_change"] + argv):
            seechange.main()
        return gate, report, facade

    def test_daily_reports_the_ratio_reusing_the_facade_series(self):
        gate, report, facade = self._run(["daily", "qqq"])

        gate.assert_called_once()
        # The report must reuse the facade's series, not fetch its own snapshot.
        report.assert_called_once_with("QQQ", facade.daily_returns)

    def test_monthly_leaves_the_ratio_report_alone(self):
        gate, report, facade = self._run(["monthly", "QQQ"])

        gate.assert_not_called()
        report.assert_not_called()
        facade.visualize_percentage_change.assert_called_once_with("monthly")
