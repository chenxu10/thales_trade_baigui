"""
Daily lines-of-code change — `see_change`, but for the repo itself.


Same idea, so the same statistics and ranking functions:

* churn volatility = MAD of the period's net-LOC series (MAD exists under
  fat tails; SD does not — the same argument the QQQ pipeline makes),
* four moments (mean / SD / MAD / skew / kurtosis, plus leave-one-out
  kurtosis that drops the single most extreme observation),
* Clauset–Shalizi–Newman (CSN) tail alphas of the left tail (deletion
  magnitudes) and the right tail (addition magnitudes),
* ``find_negative_extreme_days`` / ``find_positive_extreme_days`` — the
  worst/best LOC days, the analog of the QQQ extreme-return lists,
* non-overlapping calendar periods (daily / weekly / monthly / yearly), the
  same discipline as ``volcalculator.PERIOD_RESAMPLE_RULE``.

The meta twist: ranked tables of the **longest functions**, split between
production code (the ``fentu/`` package plus top-level scripts), test code
(everything under ``tests/``), and other code (``research/``, ``scratch/``,
``teams/``) — with names and file:line locations — the refactor surface that
moves the function-length power-law alpha (see
``fentu.metaprogramming.function_length_powerlaw``).

CLI
---

    uv run python -m fentu.metaprogramming.see_code_change <timeframe> [start_date] [end_date]

      timeframes: daily | weekly | monthly | yearly
      e.g. uv run python -m fentu.metaprogramming.see_code_change daily
      e.g. uv run python -m fentu.metaprogramming.see_code_change monthly --top 20
      options: --root PATH  --top N  --commit-days-only  --no-plot  --plot-path PATH

Figure -> ``figures/see_code_change_<period>.png`` (matplotlib Agg backend).
"""
import argparse
import os
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")  # headless; the figure is a file, like the sibling gate
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fentu.explatoryservices import csn_powerlaw as csn
import fentu.explatoryservices.plotting_service as ps
import fentu.explatoryservices.see_power_law as spl
from fentu.explatoryservices.volcalculator import PERIOD_RESAMPLE_RULE
from fentu.metaprogramming.function_length_powerlaw import extract_function_lengths

# The CLI's vocabulary comes from the same resample table see_change uses:
# adding a period edits volcalculator, never the help text of either CLI.
TIMEFRAMES = tuple(PERIOD_RESAMPLE_RULE)
TIMEFRAME_MENU = ", ".join(TIMEFRAMES)

ROLLING_WINDOW = 21  # trading-month analog for the rolling churn-vol overlay


# ---------------------------------------------------------------------------
# Git history -> daily net-LOC series (pure parsing, subprocess seam below)
# ---------------------------------------------------------------------------

def parse_numstat(text):
    """Parse `git log --numstat` output into [(date, added, deleted)] rows.

    Each commit's rows follow its ``COMMIT <hash> <date>`` header line. Binary
    files report ``-`` for both counts and are read as zero; rename paths
    count only their changed lines, so the first two tab-separated fields are
    all that matters.
    """
    records = []
    date = None
    for line in text.splitlines():
        if line.startswith("COMMIT "):
            date = line.split()[2]
            continue
        if date is None or not line.strip():
            continue
        fields = line.split("\t")
        if len(fields) < 2:
            continue
        records.append((date, _int_or_zero(fields[0]), _int_or_zero(fields[1])))
    return records


def _int_or_zero(token):
    try:
        return int(token)
    except ValueError:
        return 0


def build_daily_net(records):
    """Daily net-LOC series from [(date, added, deleted)] rows.

    Zero-fills every calendar day between the first and last commit: a
    no-commit day is a real observation of a zero change, like a flat
    trading day for a price series.
    """
    if not records:
        return pd.Series(dtype=float)
    frame = pd.DataFrame(records, columns=["date", "added", "deleted"])
    per_day = frame.groupby("date")[["added", "deleted"]].sum()
    net = per_day["added"] - per_day["deleted"]
    net.index = pd.to_datetime(net.index)
    full_days = pd.date_range(net.index.min(), net.index.max(), freq="D")
    return net.reindex(full_days, fill_value=0)


def non_overlapping_period_totals(daily_net, rule):
    """Net LOC per NON-overlapping calendar period (Friday week / month-end /
    year-end). A period's change is the SUM of its daily changes — the analog
    of a period log return for prices. Daily passes through unchanged."""
    if rule is None:
        return daily_net
    return daily_net.resample(rule).sum().dropna()


class GitHistoryRepository:
    """The only object that touches git — the subprocess analog of the
    ReturnsRepository network seam in the QQQ pipeline."""

    def numstat_log(self, root):
        command = ["git", "-C", root, "log", "--numstat",
                   "--format=COMMIT %H %ad", "--date=short"]
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(f"git log failed: {completed.stderr.strip()}")
        return completed.stdout

    def daily_net(self, root):
        return build_daily_net(parse_numstat(self.numstat_log(root)))


# ---------------------------------------------------------------------------
# Facade: the same surface VolatilityFacade offers, for LOC changes
# ---------------------------------------------------------------------------

class CodeChangeFacade:
    """Thin orchestrator: git history -> period net-LOC series -> the same
    statistics and ranking functions see_change offers for prices."""

    def __init__(self, root=None, start_date=None, end_date=None,
                 repository=None, commit_days_only=False):
        self.root = root or os.getcwd()
        self.start_date = start_date
        self.end_date = end_date
        self.commit_days_only = commit_days_only
        self._repository = repository or GitHistoryRepository()
        self._period_cache = {}
        self._windowed_cache = None

    @property
    def repo_name(self):
        return os.path.basename(os.path.abspath(self.root))

    def _windowed_daily(self):
        if self._windowed_cache is None:
            daily = self._repository.daily_net(self.root)
            if self.start_date is not None:
                daily = daily[daily.index >= pd.Timestamp(self.start_date)]
            if self.end_date is not None:
                daily = daily[daily.index <= pd.Timestamp(self.end_date)]
            if self.commit_days_only:
                daily = daily[daily != 0]
            self._windowed_cache = daily
        return self._windowed_cache

    @property
    def windowed_daily(self):
        return self._windowed_daily()

    def _get_period(self, period):
        cached = self._period_cache.get(period)
        if cached is None:
            daily = self._windowed_daily()
            self._period_cache[period] = non_overlapping_period_totals(
                daily, PERIOD_RESAMPLE_RULE[period])
        return self._period_cache[period]

    @property
    def daily_changes(self):
        return self._get_period("daily")

    @property
    def weekly_changes(self):
        return self._get_period("weekly")

    @property
    def monthly_changes(self):
        return self._get_period("monthly")

    @property
    def yearly_changes(self):
        return self._get_period("yearly")

    @property
    def return_periods(self):
        return {
            "daily": self.daily_changes,
            "weekly": self.weekly_changes,
            "monthly": self.monthly_changes,
            "yearly": self.yearly_changes,
        }

    # --- statistics --------------------------------------------------------

    def churn_volatility(self, period="daily"):
        """MAD of the period's net-LOC changes — "how many lines does a
        typical period move", the code analog of daily volatility."""
        changes = self._get_period(period)
        return (changes - changes.mean()).abs().mean()

    def four_moments(self, period="daily"):
        return ps.calculate_four_moments(self._get_period(period))

    def tail_fits(self, period="daily"):
        """Clauset–Shalizi–Newman (CSN) power-law fits of both tails. Returns
        {"left": fit, "right": fit}; each fit carries alpha / x_min / n_tail
        like the QQQ panels."""
        changes = self._get_period(period)
        left = (-changes[changes < 0]).values
        right = changes[changes > 0].values
        return {"left": csn.fit_power_law_continuous(left),
                "right": csn.fit_power_law_continuous(right)}

    # --- ranking functions (the extreme-return analog) ---------------------

    def _find_extreme_days(self, period, k, threshold, side):
        changes = self._get_period(period)
        ascending = side == "negative"
        compare = (lambda r, t: r < t) if side == "negative" else (lambda r, t: r > t)
        if k is not None:
            return changes.sort_values(ascending=ascending).head(k)
        if threshold is not None:
            return changes.loc[compare(changes, threshold)].sort_values(ascending=ascending)
        raise ValueError("Either k or threshold must be specified")

    def find_negative_extreme_days(self, period="daily", k=None, threshold=None):
        """Worst days: the biggest net deletions, most extreme first."""
        return self._find_extreme_days(period, k, threshold, side="negative")

    def find_positive_extreme_days(self, period="daily", k=None, threshold=None):
        """Best days: the biggest net additions, most extreme first."""
        return self._find_extreme_days(period, k, threshold, side="positive")

    # --- visualization -----------------------------------------------------

    def prepare_visualization_data(self, period="daily"):
        changes = self._get_period(period)
        left_tail = (-changes[changes < 0]).values
        right_tail = changes[changes > 0].values
        return {
            "changes": changes,
            "tails": [
                {"data": left_tail,
                 "x_min": np.min(left_tail) if len(left_tail) else None,
                 "title": "Left Tail (Deletion Magnitudes)"},
                {"data": right_tail,
                 "x_min": np.min(right_tail) if len(right_tail) else None,
                 "title": "Right Tail (Addition Magnitudes)"},
            ],
            "period": period,
            "repo": self.repo_name,
        }

    def visualize(self, period="daily", out_path=None):
        data = self.prepare_visualization_data(period)
        CodeChangeDashboard().render(data, self.windowed_daily, out_path=out_path)


# ---------------------------------------------------------------------------
# Dashboard: the see_change figure, re-pointed at the repo's own history
# ---------------------------------------------------------------------------

class CodeChangeDashboard:
    """Renders the same 2x2 + full-width layout see_change uses: QQ,
    histogram, left/right tail log-log fits on top; the daily time series
    with a rolling churn-volatility overlay below (the code analog of the
    VIX panel)."""

    def build_figure_layout(self):
        fig = plt.figure(figsize=(12, 12))
        gs = fig.add_gridspec(3, 2, height_ratios=[1, 1, 1],
                              hspace=0.45, wspace=0.25)
        ax_qq = fig.add_subplot(gs[0, 0])
        ax_hist = fig.add_subplot(gs[0, 1])
        ax_left = fig.add_subplot(gs[1, 0])
        ax_right = fig.add_subplot(gs[1, 1])
        ax_ts = fig.add_subplot(gs[2, :])
        return fig, ax_qq, ax_hist, ax_left, ax_right, ax_ts

    def plot_tail_fits(self, tails, axes):
        for tail, ax in zip(tails, axes):
            if tail["x_min"] is not None:
                spl.plot_loglog_with_fit(tail["data"], tail["x_min"],
                                         ax=ax, title=tail["title"])

    def plot_timeseries_panel(self, ax, daily):
        colors = np.where(daily.values >= 0, "tab:green", "tab:red")
        ax.bar(daily.index, daily.values, color=colors, width=1.0,
               alpha=0.55, label="net LOC / day")
        rolling = daily.rolling(ROLLING_WINDOW, min_periods=5)
        rolling_mean = rolling.mean()
        rolling_mad = daily.sub(rolling_mean).abs().rolling(
            ROLLING_WINDOW, min_periods=5).mean()
        ax.plot(rolling_mad.index, rolling_mad.values, color="orange", lw=1.6,
                label=f"{ROLLING_WINDOW}-day rolling MAD (churn vol)")
        ax.axhline(0, color="black", lw=0.6)
        ax.set_title("Daily net LOC change (full history)")
        ax.set_ylabel("net lines changed")
        ax.legend(loc="upper left")
        ax.grid(True, alpha=0.3)

    def _plot_histogram_panel(self, ax, changes, period):
        try:
            ps.histgram_plot(changes, ax=ax, show=False,
                             title=f"{period.capitalize()} net LOC histogram")
        except Exception:
            # the Student-t fit can give up on a spike-and-slab sample; the
            # panel must never block the figure
            ax.hist(changes.values, bins=100)
            ax.set_title(f"{period.capitalize()} net LOC histogram")

    def render(self, data, daily, out_path=None):
        fig, ax_qq, ax_hist, ax_left, ax_right, ax_ts = self.build_figure_layout()
        period = data["period"]
        changes = data["changes"]

        ps.qq_plot(changes, ax=ax_qq, show=False)
        ax_qq.set_title(f"{period.capitalize()} net LOC change QQ")
        self._plot_histogram_panel(ax_hist, changes, period)
        self.plot_tail_fits(data["tails"], [ax_left, ax_right])
        self.plot_timeseries_panel(ax_ts, daily)

        fig.suptitle(f"{data['repo']} {period.capitalize()} LOC Change (git history)",
                     fontsize=13)
        out = out_path or os.path.join("figures", f"see_code_change_{period}.png")
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        fig.savefig(out, dpi=120)
        plt.close(fig)
        print(f"\nFigure saved -> {out}")


# ---------------------------------------------------------------------------
# Longest-function rankings (production vs test)
# ---------------------------------------------------------------------------

TEST_DIR_PREFIX = "tests" + os.sep
PRODUCTION_DIR_PREFIX = "fentu" + os.sep


def classify_record(record):
    """Bucket one function record: 'production' (the fentu/ package or a
    top-level script), 'test' (under tests/), or 'other' (research/,
    scratch/, teams/ — exploratory code that is not the product)."""
    if record.file.startswith(TEST_DIR_PREFIX):
        return "test"
    if record.file.startswith(PRODUCTION_DIR_PREFIX) or os.sep not in record.file:
        return "production"
    return "other"


def partition_by_code_kind(records):
    """Split function records into (production, tests, other) lists."""
    buckets = {"production": [], "test": [], "other": []}
    for r in records:
        buckets[classify_record(r)].append(r)
    return buckets["production"], buckets["test"], buckets["other"]


def top_longest(records, top_k):
    return sorted(records, key=lambda r: r.line_count, reverse=True)[:top_k]


def print_ranking_table(records, top_k):
    """Console table of the top-k longest functions: line count, number of
    functions at that length, name, and location (file:lineno)."""
    ranked = top_longest(records, top_k)
    if not ranked:
        print("  (none)")
        return
    name_w = max(4, max(len(r.name) for r in ranked))
    loc_w = max(8, max(len(f"{r.file}:{r.lineno}") for r in ranked))
    header = (f"  {'LINE_COUNT':>10} | {'NUM_AT_LEN':>10} | "
              f"{'NAME':<{name_w}} | {'LOCATION':<{loc_w}}")
    rule = "  " + "-" * (len(header) - 2)
    print(header)
    print(rule)
    for r in ranked:
        n_at = sum(1 for x in records if x.line_count == r.line_count)
        print(f"  {r.line_count:>10} | {n_at:>10} | "
              f"{r.name:<{name_w}} | {r.file}:{r.lineno}")
    print(rule)


def print_rankings_section(title, records, top_k):
    print(f"\n{title}")
    print_ranking_table(records, top_k)


def print_function_rankings(records, top_k):
    production, tests, other = partition_by_code_kind(records)
    print_rankings_section(
        f"Longest functions in PRODUCTION code (fentu/ + top-level scripts; "
        f"{len(production)} functions, top {top_k}):", production, top_k)
    print_rankings_section(
        f"Longest functions in TEST code ({len(tests)} functions, top {top_k}):",
        tests, top_k)
    print_rankings_section(
        f"Longest functions in OTHER code (research/, scratch/, teams/; "
        f"{len(other)} functions, top {top_k}):", other, top_k)


# ---------------------------------------------------------------------------
# Console report
# ---------------------------------------------------------------------------

_PERIOD_LABELS = {"daily": "day", "weekly": "week",
                  "monthly": "month", "yearly": "year"}


def print_headline_stats(facade, period):
    daily = facade.windowed_daily
    changes = facade.return_periods[period]
    label = _PERIOD_LABELS[period]
    print(f"  days            : {len(daily)}  "
          f"({daily.index.min().date()} .. {daily.index.max().date()})")
    print(f"  commit days     : {(daily != 0).sum()}")
    print(f"  total net LOC   : {changes.sum():+.0f}")
    print(f"  churn vol (MAD) : {facade.churn_volatility(period):.1f} lines/{label}")


def print_moments(changes):
    mean, std, mad, skew, kurt, kurt_no_worst = ps.calculate_four_moments(changes)
    kurt_line = f"{kurt:.2f}"
    if kurt_no_worst is not None:
        kurt_line += f"  (drop-1-worst: {kurt_no_worst:.2f})"
    print(f"  mean            : {mean:+.1f}")
    print(f"  SD              : {std:.1f}")
    print(f"  MAD             : {mad:.1f}")
    print(f"  skew            : {skew:+.2f}")
    print(f"  kurtosis        : {kurt_line}")


def _alpha_text(fit):
    alpha = fit.get("alpha")
    if alpha is None or not np.isfinite(alpha):
        return "n/a"
    return f"{alpha:.2f}  (x_min={fit['x_min']:.1f}, n_tail={fit['n_tail']})"


def print_tail_alphas(fits):
    print(f"  left-tail alpha : {_alpha_text(fits['left'])}")
    print(f"  right-tail alpha: {_alpha_text(fits['right'])}")


def print_extreme_days(facade, period, k=10):
    print(f"  Worst {k} {period} periods (biggest net deletions):")
    for date, value in facade.find_negative_extreme_days(period, k=k).items():
        print(f"    {pd.Timestamp(date).date()}  {value:+.0f}")
    print(f"  Best {k} {period} periods (biggest net additions):")
    for date, value in facade.find_positive_extreme_days(period, k=k).items():
        print(f"    {pd.Timestamp(date).date()}  {value:+.0f}")


def print_report(facade, period, records, top_k=10):
    changes = facade.return_periods[period]
    print("=" * 64)
    print(f"CODE-CHANGE META-ANALYSIS  "
          f"[period={period.upper()}, repo={facade.repo_name}]")
    print("-" * 64)
    if len(changes) == 0:
        print("  (no git history found)")
        print("=" * 64)
        return
    print_headline_stats(facade, period)
    print_moments(changes)
    print_tail_alphas(facade.tail_fits(period))
    print_extreme_days(facade, period)
    print_function_rankings(records, top_k)
    print("=" * 64)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def print_usage():
    print("Usage: see_code_change <timeframe> [start_date] [end_date]")
    print(f"Timeframes: {TIMEFRAME_MENU}")
    print("Example: see_code_change daily")
    print("Example: see_code_change monthly 2025-01-01 2025-12-31")
    print("Options: --root PATH --top N --commit-days-only --no-plot --plot-path PATH")


def parse_arguments(argv):
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("timeframe", nargs="?")
    parser.add_argument("start_date", nargs="?")
    parser.add_argument("end_date", nargs="?")
    parser.add_argument("--root", default=None, help="repo root (default: cwd)")
    parser.add_argument("--top", type=int, default=10,
                        help="longest functions per ranking table (default: 10)")
    parser.add_argument("--commit-days-only", action="store_true",
                        help="drop days with no commits (the trading-day analog)")
    parser.add_argument("--no-plot", action="store_true", help="skip the figure")
    parser.add_argument("--plot-path", default=None, help="figure output path")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_arguments(argv if argv is not None else sys.argv[1:])
    if args.timeframe is None:
        print_usage()
        return 1
    timeframe = args.timeframe.lower()
    if timeframe not in TIMEFRAMES:
        print(f"Unknown timeframe: {timeframe}")
        print(f"Valid options: {TIMEFRAME_MENU}")
        return 1

    root = args.root or os.getcwd()
    facade = CodeChangeFacade(root=root, start_date=args.start_date,
                              end_date=args.end_date,
                              commit_days_only=args.commit_days_only)
    records = extract_function_lengths(root, cache_path=None)
    print_report(facade, timeframe, records, top_k=args.top)

    if not args.no_plot:
        out = args.plot_path or os.path.join(
            root, "figures", f"see_code_change_{timeframe}.png")
        try:
            facade.visualize(timeframe, out_path=out)
        except Exception as exc:  # plotting must never block the report
            print(f"\n(plot skipped: {exc})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
