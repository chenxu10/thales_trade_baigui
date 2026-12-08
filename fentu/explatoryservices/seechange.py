#!/usr/bin/env python3

import sys
from fentu.explatoryservices.realized_vs_implied_chart import present_butterfly_gate
from fentu.explatoryservices.std_mad_ratio import report_std_mad_ratio
from fentu.explatoryservices.volcalculator import (
    PERIOD_RESAMPLE_RULE,
    ReturnsRepository,
    VolatilityFacade,
)

# The CLI's vocabulary comes from the facade's resample table, not a second
# list kept here: adding a period edits volcalculator, never the help text too.
TIMEFRAMES = tuple(PERIOD_RESAMPLE_RULE)
TIMEFRAME_MENU = ", ".join(TIMEFRAMES)


def print_usage():
    """The help text shown when the ticker is missing; `main` then exits 1."""
    print("Usage: see_change <timeframe> <ticker> [start_date] [end_date]")
    print(f"Timeframes: {TIMEFRAME_MENU}")
    print("Example: see_change monthly SPY")
    print("Example: see_change monthly SPY 2026-03-01 2026-06-01")
    print("Example: see_change daily portfolio")
    print("Note: daily also answers \"is 10-day realized at or below implied?\"")
    print("      (the butterfly timing gate) where an implied index is declared")
    print("      for the ticker (QQQ -> ^VXN, SPY -> ^VIX).")
    print("      Leveraged funds are skipped.")


def parse_arguments(argv):
    """Return (timeframe, ticker, start_date, end_date); dates may be None.

    Quirk kept on purpose: more than four CLI arguments (dates included) drops
    both dates, exactly as the old if/elif/else did.
    """
    timeframe, ticker = argv[1].lower(), argv[2].upper()
    if len(argv) == 4:
        return timeframe, ticker, argv[3], None
    if len(argv) == 5:
        return timeframe, ticker, argv[3], argv[4]
    return timeframe, ticker, None, None


def main():
    if len(sys.argv) < 3:
        print_usage()
        sys.exit(1)

    timeframe, ticker, start_date, end_date = parse_arguments(sys.argv)

    if timeframe not in TIMEFRAMES:
        print(f"Unknown timeframe: {timeframe}")
        print(f"Valid options: {TIMEFRAME_MENU}")
        sys.exit(1)

    if ticker == "PORTFOLIO":
        from fentu.explatoryservices.portfolio_monitor import PortfolioMonitor
        PortfolioMonitor(period=timeframe).visualize()
        return

    volatility = VolatilityFacade(ticker, start_date=start_date, end_date=end_date)
    if timeframe == 'daily':
        present_butterfly_gate(
            ticker,
            returns=volatility.daily_returns,  # fetched once, shared with the QQ panel
            repository=ReturnsRepository(),  # implied index is unfiltered by design
        )
        report_std_mad_ratio(ticker, volatility.daily_returns)
    volatility.visualize_percentage_change(timeframe)

if __name__ == "__main__":
    main()
