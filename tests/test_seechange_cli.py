"""Characterization tests for the `see_change` CLI surface.

Written before tidying `seechange.py` so every structural step can be checked
against the observable contract: the help text, the rejection text, the exit
codes, how argv maps to the date window, and the accepted timeframe
vocabulary. `main()` reads `sys.argv`, so each test swaps it out; the network
seams (`VolatilityFacade`, `ReturnsRepository`, `present_butterfly_gate`) are
patched because dispatch is all this file is about.
"""

import sys
from unittest.mock import MagicMock, patch

import pytest

import fentu.explatoryservices.seechange as seechange
from fentu.explatoryservices.volcalculator import PERIOD_RESAMPLE_RULE

USAGE = (
    "Usage: see_change <timeframe> <ticker> [start_date] [end_date]\n"
    "Timeframes: daily, weekly, monthly, yearly\n"
    "Example: see_change monthly SPY\n"
    "Example: see_change monthly SPY 2026-03-01 2026-06-01\n"
    "Example: see_change daily portfolio\n"
    'Note: daily also answers "is 10-day realized at or below implied?"\n'
    "      (the butterfly timing gate) where an implied index is declared\n"
    "      for the ticker (QQQ -> ^VXN, SPY -> ^VIX).\n"
    "      Leveraged funds are skipped.\n"
)


def _main(argv):
    """Run `main()` with `sys.argv` set to `["see_change", *argv]`."""
    with patch.object(sys, "argv", ["see_change", *argv]):
        seechange.main()


def _run(argv, capsys):
    """Run `main()`; return (exit_code, stdout)."""
    with pytest.raises(SystemExit) as raised:
        _main(argv)
    return raised.value.code, capsys.readouterr().out


class TestUsage:
    def test_without_arguments_prints_help_and_exits_one(self, capsys):
        with patch.object(seechange, "VolatilityFacade") as facade:
            code, out = _run([], capsys)

        assert code == 1
        assert out == USAGE
        facade.assert_not_called()

    def test_help_lists_the_timeframes_in_resample_table_order(self):
        assert ", ".join(PERIOD_RESAMPLE_RULE) == "daily, weekly, monthly, yearly"


class TestTimeframeValidation:
    def test_unknown_timeframe_is_named_lowercased_and_exits_one(self, capsys):
        with patch.object(seechange, "VolatilityFacade") as facade:
            code, out = _run(["Bogus", "spy"], capsys)

        assert code == 1
        assert out == ("Unknown timeframe: bogus\n"
                       "Valid options: daily, weekly, monthly, yearly\n")
        facade.assert_not_called()

    @pytest.mark.parametrize("timeframe", list(PERIOD_RESAMPLE_RULE))
    def test_every_resample_period_is_accepted(self, timeframe):
        facade = MagicMock(name="VolatilityFacade")
        with patch.object(seechange, "VolatilityFacade", return_value=facade), \
             patch.object(seechange, "present_butterfly_gate"), \
             patch.object(seechange, "report_std_mad_ratio"), \
             patch.object(seechange, "ReturnsRepository"):
            _main([timeframe, "qqq"])

        facade.visualize_percentage_change.assert_called_once_with(timeframe)


class TestDateWindow:
    """argv positions 3 and 4 are start and end date; the rest keep today's quirk."""

    @pytest.mark.parametrize("argv, expected", [
        (["daily", "FAKE"], (None, None)),
        (["daily", "FAKE", "2025-03-01"], ("2025-03-01", None)),
        (["daily", "FAKE", "2025-03-01", "2025-06-01"],
         ("2025-03-01", "2025-06-01")),
        # Quirk, pinned on purpose: a fifth argument drops both dates.
        (["daily", "FAKE", "2025-03-01", "2025-06-01", "extra"], (None, None)),
    ])
    def test_dates_reach_the_facade(self, argv, expected):
        with patch.object(seechange, "VolatilityFacade") as facade, \
             patch.object(seechange, "present_butterfly_gate"), \
             patch.object(seechange, "report_std_mad_ratio"), \
             patch.object(seechange, "ReturnsRepository"):
            _main(argv)

        facade.assert_called_once_with(
            "FAKE", start_date=expected[0], end_date=expected[1])
