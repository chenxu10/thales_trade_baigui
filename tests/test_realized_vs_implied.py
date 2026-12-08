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
8. implied_ticker_for only returns a proxy it can honestly compare against:
   QQQ -> ^VXN, SPY -> ^VIX, and None for anything else. A 3x fund's realized
   volatility can never be compared to a 1x index's implied volatility.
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
    VolatilityGate,
    annualized_realized_vol,
    build_gate_view,
    implied_ticker_for,
    report_gate,
    rolling_annualized_realized_vol,
)
from fentu.explatoryservices.realized_vs_implied_chart import (
    RealizedVsImpliedChart,
    present_butterfly_gate,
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

    def test_spy_uses_the_sp_500_implied_index(self):
        assert implied_ticker_for("SPY") == "^VIX"

    def test_undeclared_instrument_has_no_implied_proxy(self):
        """IBM options are not priced by VIX, so the gate must say so, not guess."""
        assert implied_ticker_for("IBM") is None

    def test_leveraged_fund_is_never_compared_to_a_one_x_index(self):
        """TQQQ's realized vol is ~3x the index vol that ^VIX/^VXN quote.

        Comparing the two is a unit mismatch: realized is structurally 3x "too
        hot", so the gate can only ever be red. No proxy is the honest answer.
        """
        assert implied_ticker_for("TQQQ") is None


class TestGateAlignment:
    def test_uses_last_common_date_and_reads_points_as_decimals(self):
        returns = _alt_returns(30)
        implied_points = 18.0
        # The implied index is two trading days stale, as ^VXN often is.
        implied = _flat_implied(28, implied_points)

        gate = build_gate_view(returns, implied, window=10).gate

        assert gate.as_of == returns.index[27]
        assert gate.implied == pytest.approx(implied_points / 100)
        assert gate.realized == pytest.approx(ONE_PCT * np.sqrt(TRADING_DAYS))
        assert gate.is_good_time is True

    def test_no_verdict_without_enough_history(self):
        view = build_gate_view(_alt_returns(5), _flat_implied(5, 18.0), window=10)

        assert view.gate is None


class TestChart:
    def _chart(self, returns, implied):
        view = build_gate_view(returns, implied)
        chart = RealizedVsImpliedChart(instrument="QQQ", implied_label="VXN")
        fig = chart.plot(view)
        return fig, view

    def test_draws_both_series_and_shades_the_good_stretch(self):
        fig, view = self._chart(_alt_returns(40), _flat_implied(40, 30.0))
        ax = fig.axes[0]

        labels = [line.get_label() for line in ax.get_lines()]
        assert any("realized" in label for label in labels)
        assert any("implied" in label for label in labels)
        # Green/red shading of the stretches, not just two bare lines.
        assert len(ax.collections) >= 1
        assert view.gate is not None and view.gate.is_good_time is True
        plt.close(fig)

    def test_banner_says_no_when_realized_runs_hot(self):
        fig, view = self._chart(
            _alt_returns(40, daily_move=0.03), _flat_implied(40, 5.0))

        banner = " ".join(text.get_text() for text in fig.axes[0].texts)
        assert view.gate.is_good_time is False
        assert "not a good time" in banner.lower()
        plt.close(fig)

    def test_reports_unavailable_implied_instead_of_raising(self):
        fig, view = self._chart(_alt_returns(40), pd.Series(dtype=float))

        assert view.gate is None
        surface = " ".join(text.get_text() for text in fig.axes[0].texts)
        assert "unavailable" in surface.lower()
        plt.close(fig)


class _FakeRepository:
    """Duck-typed stand-in for ReturnsRepository: implied index only, no I/O.

    It deliberately has no `get_returns`: the gate takes the returns from its
    caller, so a regression that re-fetches them fails here with AttributeError.
    """

    def __init__(self, implied_points=None, implied_fails=False):
        self._implied_points = implied_points
        self._implied_fails = implied_fails
        self.implied_requests = []

    def get_index_prices(self, instrument):
        self.implied_requests.append(instrument)
        if self._implied_fails:
            raise RuntimeError("yfinance hiccup")
        return self._implied_points


class TestPresentButterflyGate:
    def test_prints_the_verdict_and_names_the_implied_index(self, capsys):
        repository = _FakeRepository(implied_points=_flat_implied(40, 30.0))

        gate = present_butterfly_gate("qqq", _alt_returns(40), repository=repository)

        printed = capsys.readouterr().out
        assert gate.is_good_time is True
        assert "10-day realized at or below implied" in printed
        assert "VXN" in printed
        assert "good time to launch a butterfly" in printed.lower()
        plt.close("all")

    def test_missing_implied_index_is_reported_not_raised(self, capsys):
        repository = _FakeRepository(implied_fails=True)

        gate = present_butterfly_gate("QQQ", _alt_returns(40), repository=repository)

        assert gate is None
        assert "unavailable" in capsys.readouterr().out.lower()
        plt.close("all")

    def test_instrument_without_an_implied_proxy_is_skipped_before_any_fetch(
            self, capsys):
        """TQQQ: no chart, no verdict, and no index fetch to compare against."""
        repository = _FakeRepository(implied_points=_flat_implied(40, 30.0))
        figures_before = plt.get_fignums()

        gate = present_butterfly_gate("TQQQ", _alt_returns(40),
                                      repository=repository)

        assert gate is None
        assert "butterfly gate skipped" in capsys.readouterr().out.lower()
        assert repository.implied_requests == []
        assert plt.get_fignums() == figures_before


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

        gate = MagicMock(name="present_butterfly_gate")
        facade = MagicMock(name="VolatilityFacade")
        with patch.object(seechange, "VolatilityFacade", return_value=facade), \
             patch.object(seechange, "ReturnsRepository"), \
             patch.object(seechange, "present_butterfly_gate", gate), \
             patch.object(seechange, "report_std_mad_ratio"), \
             patch.object(sys, "argv", ["see_change"] + argv):
            seechange.main()
        return gate, facade

    def test_daily_asks_the_gate_for_the_ticker(self):
        gate, facade = self._run(["daily", "qqq"])

        gate.assert_called_once()
        assert gate.call_args.args[0] == "QQQ"
        # The gate must reuse the facade's series, not fetch its own snapshot.
        assert gate.call_args.kwargs["returns"] is facade.daily_returns

    def test_monthly_leaves_the_gate_alone(self):
        gate, facade = self._run(["monthly", "QQQ"])

        gate.assert_not_called()
        facade.visualize_percentage_change.assert_called_once_with("monthly")


class TestGateView:
    def test_the_drawn_series_ends_on_the_gates_as_of_date(self):
        """One join: the banner's date and the plotted series are the same data."""
        returns = _alt_returns(40)
        implied = _flat_implied(36, 30.0)  # implied index four trading days staler

        view = build_gate_view(returns, implied)

        assert view.gate.as_of == implied.index[-1]
        assert view.realized.index[-1] == view.gate.as_of
        assert view.implied.index[-1] == view.gate.as_of


class TestReportGate:
    """The terminal line must be testable without drawing anything."""

    def test_reports_the_verdict_with_caps_readable_numbers(self, capsys):
        gate = VolatilityGate(as_of=_dates(1)[0], realized=0.124, implied=0.385,
                              window=10)
        figures_before = plt.get_fignums()

        report_gate("QQQ", "^VXN", gate)

        printed = capsys.readouterr().out
        assert "QQQ" in printed
        assert "^VXN" in printed
        assert "12.4%" in printed and "38.5%" in printed
        assert plt.get_fignums() == figures_before

    def test_reports_unavailable_instead_of_a_verdict(self, capsys):
        report_gate("QQQ", "^VXN", None)

        assert "unavailable" in capsys.readouterr().out.lower()
