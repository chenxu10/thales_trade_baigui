"""
Butterfly timing gate: "Is 10-day realized at or below implied?"

Story: as a trader, when I call `see_change daily QQQ` I want a chart that
answers one question — is the last 10 trading days' realized volatility at or
below the implied volatility the market is charging?  

Test list (Kent: written before the first test, kept visible):

1. annualized_realized_vol matches std(returns) * sqrt(252) on known data
2. ... uses only the last `window` observations, not the whole history
3. ... raises on fewer than two observations (no vol of one number)
4. rolling_annualized_realized_vol is NaN before `window` observations
5. gate is a good time when realized <= implied (boundary included)
6. gate is NOT a good time when realized > implied
7. headline asks the 10-day question and states the answer in percentages
8. implied_ticker_for maps QQQ to ^VXN and everything else to ^VIX
9. gate aligns realized and implied on their last COMMON date, and reads
    index vol points (e.g. 18.0) as decimals (0.18) — the period label must
    never say "today" when the implied series stops earlier
10. chart draws realized + implied lines, shades good/bad stretches, and
    prints the verdict banner
11. chart degrades to "implied unavailable" instead of raising when the
    implied index cannot be fetched

Network I/O is injected everywhere, mirroring test_volcalculator_seams.py.
"""
import numpy as np
import pandas as pd
import pytest

import matplotlib
matplotlib.use("Agg")  # headless rendering for tests
import matplotlib.pyplot as plt

from fentu.explatoryservices.realized_vs_implied import (
    RealizedVsImpliedChart,
    VolatilityGate,
    annualized_realized_vol,
    evaluate_gate,
    implied_ticker_for,
    rolling_annualized_realized_vol,
    show_butterfly_gate,
)

TRADING_DAYS = 252
ONE_PCT = 0.01


def _dates(periods, start="2026-01-01"):
    return pd.bdate_range(start, periods=periods)


def _alt_returns(periods, daily_move=ONE_PCT, start="2026-01-01"):
    """Alternating +/- move: population std is exactly `daily_move`."""
    values = ([daily_move, -daily_move] * ((periods + 1) // 2))[:periods]
    return pd.Series(values, index=_dates(periods, start), name="ret")


def _flat_implied(periods, points, start="2026-01-01"):
    return pd.Series(float(points), index=_dates(periods, start), name="implied")


class TestAnnualizedRealizedVol:
    def test_matches_std_times_sqrt_of_trading_days(self):
        returns = _alt_returns(10)
        expected = ONE_PCT * np.sqrt(TRADING_DAYS)
        assert annualized_realized_vol(returns, window=10) == pytest.approx(expected)

    def test_uses_only_the_last_window_of_returns(self):
        calm = _alt_returns(10)
        wild = pd.Series([0.10, -0.10] * 5, index=_dates(10, "2025-11-03"))
        returns = pd.concat([wild, calm])

        expected = ONE_PCT * np.sqrt(TRADING_DAYS)
        assert annualized_realized_vol(returns, window=10) == pytest.approx(expected)

    def test_raises_when_there_is_only_one_observation(self):
        with pytest.raises(ValueError):
            annualized_realized_vol(pd.Series([0.01], index=_dates(1)), window=10)


class TestRollingRealizedVol:
    def test_is_nan_until_the_window_is_full(self):
        rolling = rolling_annualized_realized_vol(_alt_returns(20), window=10)

        assert rolling.iloc[:9].isna().all()
        assert rolling.iloc[9:].notna().all()
        assert rolling.iloc[-1] == pytest.approx(ONE_PCT * np.sqrt(TRADING_DAYS))


class TestVerdict:
    def test_good_time_when_realized_equals_implied(self):
        gate = VolatilityGate(as_of=_dates(1)[0], realized=0.18, implied=0.18, window=10)

        assert gate.is_good_time is True
        assert gate.answer == "YES"

    def test_good_time_when_realized_is_below_implied(self):
        gate = VolatilityGate(as_of=_dates(1)[0], realized=0.12, implied=0.18, window=10)

        assert gate.is_good_time is True
        assert gate.spread == pytest.approx(0.12 - 0.18)

    def test_not_a_good_time_when_realized_is_above_implied(self):
        gate = VolatilityGate(as_of=_dates(1)[0], realized=0.41, implied=0.18, window=10)

        assert gate.is_good_time is False
        assert gate.answer == "NO"
        assert "not a good time to launch a butterfly" in gate.headline().lower()

    def test_headline_asks_the_question_and_gives_percentages(self):
        gate = VolatilityGate(as_of=_dates(1)[0], realized=0.124, implied=0.385, window=10)

        headline = gate.headline()
        assert "10-day realized at or below implied" in headline
        assert "12.4%" in headline
        assert "38.5%" in headline
        assert "10-day" in headline


class TestImpliedTicker:
    def test_qqq_uses_the_nasdaq_100_implied_index(self):
        assert implied_ticker_for("QQQ") == "^VXN"

    def test_other_instruments_fall_back_to_vix(self):
        assert implied_ticker_for("SPY") == "^VIX"
        assert implied_ticker_for("IBM") == "^VIX"


class TestGateAlignment:
    def test_uses_last_common_date_and_reads_points_as_decimals(self):
        returns = _alt_returns(30)
        implied_points = 18.0
        # The implied index is two trading days stale, as ^VXN often is.
        implied = _flat_implied(28, implied_points)

        gate = evaluate_gate(returns, implied, window=10)

        assert gate.as_of == returns.index[27]
        assert gate.implied == pytest.approx(implied_points / 100)
        assert gate.realized == pytest.approx(ONE_PCT * np.sqrt(TRADING_DAYS))
        assert gate.is_good_time is True

    def test_no_verdict_without_enough_history(self):
        assert evaluate_gate(_alt_returns(5), _flat_implied(5, 18.0), window=10) is None


class TestChart:
    def _chart(self, returns, implied):
        chart = RealizedVsImpliedChart(instrument="QQQ", implied_label="VXN")
        fig = chart.plot(returns, implied)
        return fig, chart

    def test_draws_both_series_and_shades_the_good_stretch(self):
        fig, chart = self._chart(_alt_returns(40), _flat_implied(40, 30.0))
        ax = fig.axes[0]

        labels = [line.get_label() for line in ax.get_lines()]
        assert any("realized" in label for label in labels)
        assert any("implied" in label for label in labels)
        # Green/red shading of the stretches, not just two bare lines.
        assert len(ax.collections) >= 1
        assert chart.gate is not None and chart.gate.is_good_time is True
        plt.close(fig)

    def test_banner_says_no_when_realized_runs_hot(self):
        fig, chart = self._chart(
            _alt_returns(40, daily_move=0.03), _flat_implied(40, 5.0))

        banner = " ".join(text.get_text() for text in fig.axes[0].texts)
        assert chart.gate.is_good_time is False
        assert "not a good time" in banner.lower()
        plt.close(fig)

    def test_reports_unavailable_implied_instead_of_raising(self):
        fig, chart = self._chart(_alt_returns(40), pd.Series(dtype=float))

        assert chart.gate is None
        surface = " ".join(text.get_text() for text in fig.axes[0].texts)
        assert "unavailable" in surface.lower()
        plt.close(fig)


class _FakeRepository:
    """Duck-typed stand-in for ReturnsRepository: no network, no disk."""

    def __init__(self, returns, implied_points=None, implied_fails=False):
        self._returns = returns
        self._implied_points = implied_points
        self._implied_fails = implied_fails

    def get_returns(self, instrument, period_length):
        assert period_length == 1, "the gate is defined on daily returns"
        return self._returns

    def get_index_prices(self, instrument):
        if self._implied_fails:
            raise RuntimeError("yfinance hiccup")
        return self._implied_points


class TestShowButterflyGate:
    def test_prints_the_verdict_and_names_the_implied_index(self, capsys):
        repository = _FakeRepository(
            returns=_alt_returns(40), implied_points=_flat_implied(40, 30.0))

        gate = show_butterfly_gate("qqq", repository=repository)

        printed = capsys.readouterr().out
        assert gate.is_good_time is True
        assert "10-day realized at or below implied" in printed
        assert "VXN" in printed
        assert "good time to launch a butterfly" in printed.lower()
        plt.close("all")

    def test_missing_implied_index_is_reported_not_raised(self, capsys):
        repository = _FakeRepository(
            returns=_alt_returns(40), implied_fails=True)

        gate = show_butterfly_gate("QQQ", repository=repository)

        assert gate is None
        assert "unavailable" in capsys.readouterr().out.lower()
        plt.close("all")


class TestIndexCloseSeam:
    def test_repository_serves_any_index_close_unfiltered(self):
        from unittest.mock import MagicMock
        from fentu.explatoryservices.volcalculator import ReturnsRepository

        repository = ReturnsRepository(start_date="2020-01-01", end_date="2020-01-31")
        repository._raw_open_high_low_close = MagicMock(
            return_value=pd.DataFrame({"Open": [1.0, 2.0], "Close": [18.0, 19.0]},
                                      index=_dates(2)))

        closes = repository.get_index_prices("^VXN")

        assert list(closes.values) == [18.0, 19.0]
        repository._raw_open_high_low_close.assert_called_once_with("^VXN")


class TestSeeChangeWiring:
    """`see_change daily QQQ` must open the gate; other timeframes must not."""

    def _run(self, argv):
        import sys
        from unittest.mock import MagicMock, patch
        import fentu.explatoryservices.seechange as seechange

        gate = MagicMock(name="show_butterfly_gate")
        facade = MagicMock(name="VolatilityFacade")
        with patch.object(seechange, "VolatilityFacade", return_value=facade), \
             patch.object(seechange, "ReturnsRepository"), \
             patch.object(seechange, "show_butterfly_gate", gate), \
             patch.object(sys, "argv", ["see_change"] + argv):
            seechange.main()
        return gate, facade

    def test_daily_asks_the_gate_for_the_ticker(self):
        gate, _ = self._run(["daily", "qqq"])

        gate.assert_called_once()
        assert gate.call_args.args[0] == "QQQ"

    def test_monthly_leaves_the_gate_alone(self):
        gate, facade = self._run(["monthly", "QQQ"])

        gate.assert_not_called()
        facade.visualize_percentage_change.assert_called_once_with("monthly")
