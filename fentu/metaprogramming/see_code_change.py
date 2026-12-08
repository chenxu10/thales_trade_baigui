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
  worst/best LOC days, the analog of the QQQ extreme-return lists; each day
  is localized to the single file and single function where its change
  concentrated (daily table),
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
import ast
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

def parse_numstat_rows(text):
    """Parse `git log --numstat` into [(hash, date, [(path, added, deleted), ...])].

    Keeps the commit identity and file paths that the flat view drops, so a
    day's net-LOC change can be localized to the file (and function) where it
    concentrated. Binary files report ``-`` for both counts and are read as
    zero; rename paths appear as ``{old => new}`` and count only their
    changed lines.
    """
    rows = []
    commit_hash = None
    commit_date = None
    files = []
    for line in text.splitlines():
        if line.startswith("COMMIT "):
            if commit_hash is not None:
                rows.append((commit_hash, commit_date, files))
            commit_hash = line.split()[1]
            commit_date = line.split()[2]
            files = []
            continue
        if commit_hash is None or not line.strip():
            continue
        fields = line.split("\t")
        if len(fields) < 3:
            continue
        files.append((fields[2], _int_or_zero(fields[0]), _int_or_zero(fields[1])))
    if commit_hash is not None:
        rows.append((commit_hash, commit_date, files))
    return rows


def parse_numstat(text):
    """Flat [(date, added, deleted)] per changed file — the daily-net building
    block. Commit identity lives in ``parse_numstat_rows``."""
    return [(date, added, deleted)
            for _, date, files in parse_numstat_rows(text)
            for _, added, deleted in files]


def _rename_sides(path):
    """Split a ``{old => new}`` numstat path into (old, new); plain paths
    return (path, path). The braces enclose only the divergent segment, so
    the shared suffix after the closing brace belongs to both sides."""
    if " => " not in path:
        return path, path
    left, right = path.split(" => ", 1)
    open_brace = left.rfind("{")
    old_seg = left[:open_brace] + left[open_brace + 1:] if open_brace >= 0 else left
    close_brace = right.find("}")
    if close_brace < 0:
        return old_seg, right
    suffix = right[close_brace + 1:]
    return old_seg + suffix, right[:close_brace] + suffix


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

    def _git(self, root, *args):
        """Run git in `root`; returns (returncode, stdout, stderr) as text."""
        command = ["git", "-C", root, *args]
        completed = subprocess.run(command, capture_output=True, text=True)
        return completed.returncode, completed.stdout, completed.stderr

    def numstat_log(self, root):
        code, out, err = self._git(root, "log", "--numstat",
                                   "--format=COMMIT %H %ad", "--date=short")
        if code != 0:
            raise RuntimeError(f"git log failed: {err.strip()}")
        return out

    def numstat_rows(self, root):
        return parse_numstat_rows(self.numstat_log(root))

    def diff_unified_zero(self, root, commit, path):
        """Unified-0 diff of one commit for one file (empty string on failure)."""
        code, out, _ = self._git(root, "show", "--format=", "--unified=0",
                                 commit, "--", path)
        return out if code == 0 else ""

    def source_at(self, root, commit, path):
        """File content at a commit (None when the path is absent there)."""
        code, out, _ = self._git(root, "show", f"{commit}:{path}")
        return out if code == 0 else None

    def daily_net(self, root):
        return build_daily_net(parse_numstat(self.numstat_log(root)))


# ---------------------------------------------------------------------------
# Localizing a day's change to one file and one function (pure parts)
# ---------------------------------------------------------------------------

def day_file_churn(rows, date):
    """Per-file (added, deleted) for one calendar date, keyed by the new-side
    path of each rename."""
    churn = {}
    for _, commit_date, files in rows:
        if commit_date != date:
            continue
        for path, added, deleted in files:
            _, new_path = _rename_sides(path)
            previous = churn.get(new_path, (0, 0))
            churn[new_path] = (previous[0] + added, previous[1] + deleted)
    return churn


def hot_file(churn, side):
    """The single file where the day's change concentrated.

    Preference order, always taking the largest |net| in the side's
    direction: (1) Python files whose net matches the side — the ones with
    functions, (2) any file whose net matches the side, (3) any file."""
    sign = -1 if side == "negative" else 1
    net = lambda p: sign * (churn[p][0] - churn[p][1])
    matches = lambda p: net(p) > 0
    python = [p for p in churn if p.endswith(".py")]
    matching_python = [p for p in python if matches(p)]
    matching = [p for p in churn if matches(p)]
    pool = matching_python or matching or python or list(churn)
    return max(pool, key=net)


def _diff_line_kind(line):
    """'context' / 'removed' / 'added' for a unified-diff body line; None for
    file headers and other metadata."""
    if line.startswith(" "):
        return "context"
    if line.startswith("-") and not line.startswith("---"):
        return "removed"
    if line.startswith("+") and not line.startswith("+++"):
        return "added"
    return None


def changed_lines_in_diff(diff_text):
    """New-file line numbers touched by a unified-0 diff.

    Added lines land exactly; removed lines are pinned to the new-file
    position where the deletion occurred (the line the change borders).
    """
    changed = []
    new_lineno = None
    for line in diff_text.splitlines():
        if line.startswith("@@"):
            new_lineno = _hunk_new_start(line)
            continue
        if new_lineno is None:
            continue
        kind = _diff_line_kind(line)
        if kind == "context":
            new_lineno += 1
        elif kind == "removed":
            changed.append(new_lineno)
        elif kind == "added":
            changed.append(new_lineno)
            new_lineno += 1
    return changed


def _hunk_new_start(header):
    """New-file start line from an ``@@ -a,b +c,d @@`` hunk header."""
    try:
        return int(header.split("+")[1].split(",")[0].split()[0])
    except (IndexError, ValueError):
        return None


def functions_in_source(src):
    """[(name, start_lineno, end_lineno)] for every def/async def, nested
    ones included, from Python source text ([] for non-Python source)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    return [(node.name, node.lineno, node.end_lineno)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]


def function_with_most_changes(changed_lines, funcs):
    """The function covering the most changed lines; ties go to the most
    specific (innermost) one. Returns (name, count) or None."""
    ranked = []
    for name, start, end in funcs:
        count = sum(1 for ln in changed_lines if start <= ln <= end)
        if count:
            ranked.append((count, -(end - start + 1), name))
    if not ranked:
        return None
    count, _, name = max(ranked)
    return name, count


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
        self._rows_cache = None

    def _rows(self):
        if self._rows_cache is None:
            self._rows_cache = self._repository.numstat_rows(self.root)
        return self._rows_cache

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

    # --- localizing a day's change to one file and one function -------------

    def day_change_locus(self, date, side):
        """Where a day's net-LOC change concentrated.

        Returns (file, added, deleted, function) for the single file (and
        single function) carrying the day's extreme — or None when the day
        has no file rows. ``function`` is None when the file is not Python or
        the change has no enclosing function.
        """
        iso = pd.Timestamp(date).date().isoformat()
        churn = day_file_churn(self._rows(), iso)
        if not churn:
            return None
        file = hot_file(churn, side)
        added, deleted = churn[file]
        return file, added, deleted, self._function_in_file_on_day(file, iso)

    def _function_in_file_on_day(self, file, iso):
        """The function covering the most changed lines across the day's
        commits to `file`."""
        counts = {}
        for commit_hash, commit_date, files in self._rows():
            if commit_date != iso:
                continue
            for path, _, _ in files:
                old_path, new_path = _rename_sides(path)
                if new_path != file:
                    continue
                winner = self._commit_function_changes(commit_hash, old_path, new_path)
                if winner:
                    name, count = winner
                    counts[name] = counts.get(name, 0) + count
        if not counts:
            return None
        name = max(counts, key=counts.get)
        return name, counts[name]

    def _commit_function_changes(self, commit_hash, old_path, new_path):
        """The function covering the most changed lines in one commit to a
        file, mapped against the file's content at that commit — or its
        parent's, when the commit deletes the file. Returns (name, count)
        or None."""
        source = self._repository.source_at(self.root, commit_hash, new_path)
        from_parent = source is None
        if from_parent:
            source = self._repository.source_at(
                self.root, commit_hash + "^", old_path)
        if source is None:
            return None
        funcs = functions_in_source(source)
        if not funcs:
            return None
        if from_parent:
            changed = list(range(1, source.count("\n") + 2))
        else:
            diff = self._repository.diff_unified_zero(
                self.root, commit_hash, new_path)
            changed = changed_lines_in_diff(diff)
        return function_with_most_changes(changed, funcs)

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


def _table_rule(header):
    """The dashed rule beneath a table header, indented like the rows."""
    return "  " + "-" * (len(header) - 2)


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
    print(header)
    print(_table_rule(header))
    for r in ranked:
        n_at = sum(1 for x in records if x.line_count == r.line_count)
        print(f"  {r.line_count:>10} | {n_at:>10} | "
              f"{r.name:<{name_w}} | {r.file}:{r.lineno}")
    print(_table_rule(header))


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
    if period == "daily":
        _print_extreme_day_table(facade, side="negative", k=k)
        _print_extreme_day_table(facade, side="positive", k=k)
        return
    print(f"  Worst {k} {period} periods (biggest net deletions):")
    for date, value in facade.find_negative_extreme_days(period, k=k).items():
        print(f"    {pd.Timestamp(date).date()}  {value:+.0f}")
    print(f"  Best {k} {period} periods (biggest net additions):")
    for date, value in facade.find_positive_extreme_days(period, k=k).items():
        print(f"    {pd.Timestamp(date).date()}  {value:+.0f}")


def _extreme_day_rows(facade, side, k):
    """[(date, net, file_cell, function_cell)] for one table, file and
    function localized per day."""
    finder = (facade.find_negative_extreme_days if side == "negative"
              else facade.find_positive_extreme_days)
    rows = []
    for date, value in finder("daily", k=k).items():
        file_cell, function_cell = _locus_cells(facade.day_change_locus(date, side))
        rows.append((pd.Timestamp(date).date(), value, file_cell, function_cell))
    return rows


def _locus_cells(locus):
    """(file, function) table cells for a day's change locus; '-' when there
    is no locus or the change sits outside any Python function."""
    if locus is None:
        return "-", "-"
    file, added, deleted, function = locus
    file_cell = f"{file} ({added - deleted:+d})"
    function_cell = f"{function[0]} ({function[1]} lines)" if function else "-"
    return file_cell, function_cell


def _print_extreme_day_table(facade, side, k):
    label = "Worst" if side == "negative" else "Best"
    what = "net deletions" if side == "negative" else "net additions"
    rows = _extreme_day_rows(facade, side, k)
    file_w = max(12, max(len(r[2]) for r in rows))
    func_w = max(12, max(len(r[3]) for r in rows))
    header = (f"  {'DATE':>12} | {'NET':>7} | {'FILE (day Δ)':<{file_w}} | "
              f"{'FUNCTION (changed lines)':<{func_w}}")
    print(f"  {label} {k} daily periods (biggest {what}):")
    print(header)
    print(_table_rule(header))
    for date, value, file_cell, function_cell in rows:
        print(f"  {date}  | {value:+7.0f} | {file_cell:<{file_w}} | "
              f"{function_cell:<{func_w}}")
    print(_table_rule(header))
    print("  (file Δ = that file's net change that day; '-' = the day's change")
    print("   did not sit inside a Python function, e.g. a data/asset file)")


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


def _validated_timeframe(args):
    """The lowercased, vocabulary-checked timeframe; None when main must
    exit 1 — the usage or unknown-timeframe text has already been printed."""
    if args.timeframe is None:
        print_usage()
        return None
    timeframe = args.timeframe.lower()
    if timeframe not in TIMEFRAMES:
        print(f"Unknown timeframe: {timeframe}")
        print(f"Valid options: {TIMEFRAME_MENU}")
        return None
    return timeframe


def _facade_from_args(args):
    """The CodeChangeFacade the parsed arguments describe (root defaults to
    the working directory)."""
    root = args.root or os.getcwd()
    return CodeChangeFacade(root=root, start_date=args.start_date,
                            end_date=args.end_date,
                            commit_days_only=args.commit_days_only)


def _plot_figure(facade, timeframe, plot_path):
    """Save the figure next to the analysis, never letting plotting block the
    console report."""
    out = plot_path or os.path.join(
        facade.root, "figures", f"see_code_change_{timeframe}.png")
    try:
        facade.visualize(timeframe, out_path=out)
    except Exception as exc:  # plotting must never block the report
        print(f"\n(plot skipped: {exc})")


def main(argv=None):
    args = parse_arguments(argv if argv is not None else sys.argv[1:])
    timeframe = _validated_timeframe(args)
    if timeframe is None:
        return 1

    facade = _facade_from_args(args)
    records = extract_function_lengths(facade.root, cache_path=None)
    print_report(facade, timeframe, records, top_k=args.top)

    if not args.no_plot:
        _plot_figure(facade, timeframe, args.plot_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
