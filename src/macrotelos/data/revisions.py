"""How far the first published estimate of growth ended up from the latest one."""

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd

from macrotelos.data.catalogue import Measure
from macrotelos.data.validate import comparable


@dataclass(frozen=True)
class RevisionSummary:
    """Revisions over a range of periods. Every figure is in percent or percentage points."""

    periods: int
    mean_first: float
    mean_absolute_revision: float
    largest_revision: float
    sign_changes: int


def first_and_latest(vintages: Iterable[pd.Series], measure: Measure) -> pd.DataFrame:
    """Return the first and latest estimate for each period, from vintages in order of issue.

    Growth is always computed inside one vintage, so a change of base year or units between
    vintages cannot look like a revision.
    """
    first = pd.Series(dtype=float)
    latest = pd.Series(dtype=float)
    for values in vintages:
        latest = comparable(values, measure).dropna()
        first = latest if first.empty else first.combine_first(latest)
    table = pd.DataFrame({"first": first, "latest": latest}).dropna()
    return table.assign(revision=table["latest"] - table["first"])


def summarise(table: pd.DataFrame, start: str, end: str) -> RevisionSummary:
    """Summarise revisions from period `start` to period `end`, both included."""
    chosen = table.loc[start:end]
    if chosen.empty:
        raise ValueError(f"no estimates between {start} and {end}")
    size = chosen["revision"].abs()
    return RevisionSummary(
        periods=len(chosen),
        mean_first=float(chosen["first"].mean()),
        mean_absolute_revision=float(size.mean()),
        largest_revision=float(size.max()),
        sign_changes=int((chosen["first"] * chosen["latest"] < 0).sum()),
    )
