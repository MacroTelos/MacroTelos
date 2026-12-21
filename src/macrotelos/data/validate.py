"""Validation rules. A rule that fails stops the whole download from being stored.

V01, V02 and V04 are checked while parsing, because a file that breaks them cannot be read safely.
V13 is checked when a download meets what is already stored. The rest are here.

Thresholds were measured on every pair of neighbouring OECD editions from 1999 to 2026; see
docs/VALIDATION.md, section 1.
"""

from collections.abc import Sequence
from dataclasses import replace

import numpy as np
import pandas as pd

from macrotelos.core.periods import PERIODS_PER_YEAR, Frequency, Measure, periods_behind
from macrotelos.data.catalogue import Definition, SeriesSpec
from macrotelos.data.records import Outcome, RuleResult, Vintage

LARGEST_LEVEL_JUMP = 3.5
REBASE_THRESHOLD = 0.01
SHIFT_LIMIT: dict[Measure, float] = {
    "index": 0.10,
    "level": 0.25,
    "rate": 0.25,
}  # percentage points
COMPARED: dict[Frequency, int] = {"M": 60, "Q": 40}


def comparable(values: pd.Series, measure: Measure) -> pd.Series:
    """Return figures that survive a change of base year or units, in percent.

    Prices become 12-month changes, output becomes quarterly growth and rates stay as they are.
    """
    if measure == "rate":
        return values
    lag = 12 if measure == "index" else 1
    return 100 * (values / values.shift(lag) - 1)


def check_vintages(
    spec: SeriesSpec, vintages: Sequence[Vintage], previous: Vintage | None
) -> tuple[list[Vintage], list[RuleResult]]:
    """Check vintages of one series in order of issue.

    `previous` is the stored vintage just before the first one, if any. Returns the vintages with
    `history_status` filled in, and one result per rule and vintage.
    """
    results: list[RuleResult] = []
    checked: list[Vintage] = []
    for found_vintage in vintages:
        shortest = spec.min_history_years * PERIODS_PER_YEAR[spec.frequency]
        short = int(found_vintage.values.notna().sum()) < shortest
        vintage = replace(found_vintage, history_status="short" if short else "full")
        found = [
            _plausible(spec, vintage),
            _no_gaps(spec, vintage),
            _not_from_the_future(vintage),
        ]
        if previous is not None:
            found += [
                _no_missing_edition(spec, vintage, previous),
                _history_start(vintage, previous),
                _last_period(vintage, previous),
                *_levels(spec, vintage, previous),
                _past_growth(spec, vintage, previous),
            ]
        results += [
            replace(r, series_id=vintage.series_id, vintage_id=vintage.vintage_id) for r in found
        ]
        checked.append(vintage)
        previous = vintage
    return checked, results


def _result(rule: str, problem: str | None, outcome: Outcome) -> RuleResult:
    return RuleResult(rule, "pass") if problem is None else RuleResult(rule, outcome, problem)


def _plausible(spec: SeriesSpec, vintage: Vintage) -> RuleResult:
    values = vintage.values.dropna()
    if spec.measure == "rate":
        bad = values[(values < 0) | (values > 100) | ~np.isfinite(values)]
    else:
        bad = values[(values <= 0) | ~np.isfinite(values)]
    problem = None if bad.empty else f"impossible value {bad.iloc[0]} in {bad.index[0]}"
    return _result("V03", problem, "fail")


def _no_gaps(spec: SeriesSpec, vintage: Vintage) -> RuleResult:
    """Look for periods missing inside the series, and for a series that stops too early."""
    problems = []
    gaps = vintage.values.index[vintage.values.isna()]
    if len(gaps):
        problems.append(f"no figure for {', '.join(str(p) for p in gaps[:12])}")
    last = vintage.values.index[-1]
    behind = periods_behind(last, vintage.issued_on, spec.frequency)
    if behind > spec.max_lag:
        problems.append(f"ends at {last}, {behind} periods behind; {spec.max_lag} is normal")
    return _result("V05", "; ".join(problems) or None, "warn")


def _not_from_the_future(vintage: Vintage) -> RuleResult:
    last = vintage.values.index[-1]
    early = last.end_time.date() > vintage.known_from.date()
    problem = f"{last} had not ended by {vintage.known_from.date()}" if early else None
    return _result("V06", problem, "fail")


def _no_missing_edition(spec: SeriesSpec, vintage: Vintage, previous: Vintage) -> RuleResult:
    this, before = vintage.issued_on, previous.issued_on
    months = (this.year - before.year) * 12 + this.month - before.month
    missing = spec.monthly_editions and months > 1
    return _result("V07", f"{months - 1} editions missing before this" if missing else None, "warn")


def _history_start(vintage: Vintage, previous: Vintage) -> RuleResult:
    start, before = vintage.values.index[0], previous.values.index[0]
    problem = f"starts at {start}, was {before}" if start > before else None
    if problem and vintage.history_status == "short":
        problem += f"; short, with {int(vintage.values.notna().sum())} figures"
    return _result("V08", problem, "warn")


def _last_period(vintage: Vintage, previous: Vintage) -> RuleResult:
    end, before = vintage.values.index[-1], previous.values.index[-1]
    return _result("V09", f"ends at {end}, was {before}" if end < before else None, "warn")


def _levels(spec: SeriesSpec, vintage: Vintage, previous: Vintage) -> list[RuleResult]:
    """Separate a change of units (V10) from a harmless change of base year (V12)."""
    if spec.measure == "rate":
        return []
    ratio = _median_of_recent((vintage.values / previous.values).dropna(), spec.frequency)
    if ratio is None:
        return [RuleResult("V10", "fail", "shares no periods with the previous vintage")]
    if ratio > LARGEST_LEVEL_JUMP or ratio < 1 / LARGEST_LEVEL_JUMP:
        explained = vintage.level_basis != previous.level_basis
        detail = f"levels are {ratio:.3g} times the previous vintage"
        return [RuleResult("V10", "note" if explained else "fail", detail)]
    results = [RuleResult("V10", "pass")]
    if abs(ratio - 1) > REBASE_THRESHOLD:
        results.append(RuleResult("V12", "note", f"levels rescaled by {ratio:.4g}"))
    return results


def _past_growth(spec: SeriesSpec, vintage: Vintage, previous: Vintage) -> RuleResult:
    """Detect a new definition hiding behind an unchanged label."""
    change = comparable(vintage.values, spec.measure) - comparable(previous.values, spec.measure)
    shift = _median_of_recent(change.abs().dropna(), spec.frequency)
    if shift is None:
        return RuleResult("V11", "warn", "too little shared history to compare")
    if shift <= SHIFT_LIMIT[spec.measure]:
        return RuleResult("V11", "pass")
    explained = vintage.definition_id != previous.definition_id
    detail = f"past figures moved by {shift:.3g} points"
    if explained:
        return RuleResult("V11", "note", f"{detail}: now {vintage.definition_id}")
    return RuleResult("V11", "fail", f"{detail}. The definition has probably changed")


def _median_of_recent(values: pd.Series, frequency: Frequency) -> float | None:
    return float(values.iloc[-COMPARED[frequency] :].median()) if len(values) else None


def check_identity(
    spec: SeriesSpec,
    definition: Definition,
    vintage: Vintage,
    reference: pd.Series,
    readable_from: pd.Period | None = None,
) -> RuleResult:
    """V14: compare a whole vintage with the national series it claims to be.

    The check runs in five-year blocks over the full shared history, so an old splice cannot hide
    behind a good recent match. Readable history without a reference is reported as unchecked.
    """
    if definition.reference is None:
        return _identity(vintage, "warn", f"{definition.id} has no reference series")
    mine = comparable(vintage.values, spec.measure)
    if readable_from is not None:
        # Compute first, then cut, but never use a figure from before the readable history.
        mine = comparable(vintage.values[vintage.values.index >= readable_from], spec.measure)
    theirs = (
        reference if definition.reference.already_a_rate else comparable(reference, spec.measure)
    )
    gap = (mine - theirs).abs().dropna()
    if gap.empty:
        return _identity(vintage, "fail", f"shares no periods with the {definition.id} reference")
    tolerance = definition.reference.tolerance
    blocks = gap.groupby(pd.PeriodIndex(gap.index).year // 5 * 5).median()
    bad = blocks[blocks > tolerance]
    if not bad.empty:
        years = ", ".join(
            f"{y}–{y + 4}: {g:.2f}" for y, g in zip(bad.index.tolist(), bad, strict=True)
        )
        return _identity(
            vintage,
            "fail",
            f"differs from {definition.id} by more than {tolerance} points (typical gap {years})",
        )
    notes = []
    worst = gap[gap > tolerance]
    if not worst.empty:
        notes.append(f"{len(worst)} single periods differ by more than {tolerance} points")
    first = mine.dropna().index[0]
    if first < gap.index[0]:
        notes.append(f"{first} to {gap.index[0] - 1} could not be checked")
    detail = f"matches {definition.id} over {len(gap)} periods, largest gap {gap.max():.3f}"
    if notes:
        return _identity(vintage, "warn", "; ".join([detail, *notes]))
    return _identity(vintage, "pass", detail)


def _identity(vintage: Vintage, outcome: Outcome, detail: str) -> RuleResult:
    return RuleResult("V14", outcome, detail, vintage.series_id, vintage.vintage_id)
