"""What actually happened, as published later. Models may never import this module.

A figure for GDP keeps changing for years, so "what happened" needs a definition. Four are used:

- `earliest`: the first edition that holds the figure. OECD editions are monthly, so this is the
  earliest *available here*, not proven to be the first release.
- `plus_3_months`: the edition three months after that. This is the main definition.
- `plus_24_months`: the edition 24 months after the period ended.
- `latest`: one fixed edition, named by its month, so that results do not drift.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Literal, get_args

import numpy as np
import pandas as pd

from macrotelos.core.errors import NoVintageError
from macrotelos.core.periods import Measure
from macrotelos.data.information import InformationSet, SeriesView
from macrotelos.forecasting.engine import sample_from
from macrotelos.forecasting.sample import CHANGE_OVER, Floats, Sample, in_target_units

Rule = Literal["earliest", "plus_3_months", "plus_24_months", "latest"]
RULES: tuple[Rule, ...] = get_args(Rule)
MAIN_RULE: Rule = "plus_3_months"


@dataclass(frozen=True)
class Outcome:
    """A published figure in the units of the forecast, or the reason there is none."""

    value: float | None
    reason: str = ""
    vintage_id: str | None = None


@dataclass(frozen=True)
class _Edition:
    view: SeriesView
    sample: Sample
    values: Floats

    def position(self, period: pd.Period) -> int | None:
        """Find a period's place, or None if this edition has no figure for it."""
        place = int(period.ordinal - self.sample.first.ordinal)
        inside = 0 <= place < len(self.sample)
        return place if inside and not np.isnan(self.sample.figures[place]) else None


class _NoOutcomeError(Exception):
    """Carries the reason why an outcome cannot be given."""


class OutcomeBook:
    """Every edition of one target, by the month in which it was the newest."""

    def __init__(
        self, target: str, measure: Measure, editions: Mapping[pd.Period, InformationSet]
    ) -> None:
        """`editions` maps each month to what was known when that month ended."""
        self._measure = measure
        self._editions: dict[pd.Period, _Edition] = {}
        for month in sorted(editions):
            try:
                view = editions[month].series(target)
            except NoVintageError:
                continue
            sample = sample_from(view, measure, editions[month].as_of)
            self._editions[month] = _Edition(view, sample, in_target_units(sample))
        if not self._editions:
            raise NoVintageError(f"No edition of {target!r} is stored")
        # Past the newest edition there is nothing new to read, whatever the calendar says.
        issued = max(e.view.vintage.issued_on for e in self._editions.values())
        self.last_month = pd.Period(issued, "M")

    def find(
        self, period: pd.Period, rule: Rule, definition_id: str, reference: pd.Period
    ) -> Outcome:
        """Return the outcome for a period, measured by the same definition as the forecast.

        `reference` is the month of the fixed edition that `latest` uses.
        """
        try:
            month = self._month_for(period, rule, reference)
            return self._read(period, month, definition_id)
        except _NoOutcomeError as problem:
            return Outcome(None, str(problem))

    def _month_for(self, period: pd.Period, rule: Rule, reference: pd.Period) -> pd.Period:
        first = self._first_seen.get(period.ordinal)
        if first is None:
            newest = self._editions[max(self._editions)].sample.last
            never = period <= newest
            raise _NoOutcomeError("it was never collected" if never else "it is not published yet")
        if first == min(self._editions):
            raise _NoOutcomeError("it was already in the first edition held")
        month = {
            "earliest": first,
            "plus_3_months": first + 3,
            "plus_24_months": period.asfreq("M", "end") + 24,
            "latest": reference,
        }[rule]
        if month > self.last_month:
            raise _NoOutcomeError(f"the edition of {month} is not out yet")
        if month < first:
            raise _NoOutcomeError(f"it was first published in {first}, after {month}")
        return month

    def _read(self, period: pd.Period, month: pd.Period, definition_id: str) -> Outcome:
        edition = self._editions[month]
        vintage = edition.view.vintage
        if vintage.definition_id != definition_id:
            raise _NoOutcomeError(
                f"the edition of {month} measures {vintage.definition_id}, not {definition_id}"
            )
        place = edition.position(period)
        if place is None:
            raise _NoOutcomeError(f"the edition of {month} no longer holds it")
        value = float(edition.values[place])
        if np.isnan(value):
            base = period - CHANGE_OVER[self._measure]
            raise _NoOutcomeError(f"it is a change from {base}, which was never collected")
        return Outcome(value, "", vintage.vintage_id)

    @cached_property
    def _first_seen(self) -> dict[int, pd.Period]:
        """The month in which each period first had a figure."""
        seen: dict[int, pd.Period] = {}
        for month, edition in self._editions.items():
            start = int(edition.sample.first.ordinal)
            for place in np.flatnonzero(~np.isnan(edition.sample.figures)).tolist():
                seen.setdefault(start + place, month)
        return seen
