#!/usr/bin/env python3

import sys
from fentu.explatoryservices.realized_vs_implied_chart import present_butterfly_gate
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
    print("      (the butterfly timing gate) for the ticker's implied index.")


def main():
    if len(sys.argv) < 3:
        print_usage()
        sys.exit(1)

    timeframe = sys.argv[1].lower()
    ticker = sys.argv[2].upper()

    if len(sys.argv) == 4:
        start_date = sys.argv[3]
        end_date = None
    elif len(sys.argv) == 5:
        start_date = sys.argv[3]
        end_date = sys.argv[4]
    else:
        start_date = None
        end_date = None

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
            repository=ReturnsRepository(start_date=start_date, end_date=end_date),
        )
    volatility.visualize_percentage_change(timeframe)

if __name__ == "__main__":
    main()
