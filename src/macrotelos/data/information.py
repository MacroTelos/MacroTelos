"""What was known on a date. This is the only door through which models may read data.

An `InformationSet` loads everything it will ever serve when it is created. It keeps no link to the
store, so code that holds one has no way to ask for a later date.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal

import pandas as pd

from macrotelos.core.errors import NoVintageError
from macrotelos.core.periods import Frequency, cutoff
from macrotelos.data.catalogue import Catalogue, Segment, TargetSpec
from macrotelos.data.licence import LicenceBook
from macrotelos.data.store import Store, VintageRecord

Evidence = Literal["vintage", "assumed_release"]


@dataclass(frozen=True)
class SeriesView:
    """One whole vintage of a target, exactly as published.

    `evidence` is `assumed_release` when later data were cut back using a typical publication delay.
    That is weaker than a real vintage, and results must say so.
    """

    target: str
    frequency: Frequency
    vintage: VintageRecord
    evidence: Evidence
    history_from: str | None
    attribution: str
    _values: pd.Series

    @property
    def values(self) -> pd.Series:
        """The figures by period, NaN where never collected. A fresh copy every time."""
        return self._values.copy()


class InformationSet:
    """Everything that was known at one moment. Build it with `information_set`."""

    def __init__(
        self,
        as_of: datetime,
        views: Mapping[str, SeriesView],
        reasons: Mapping[str, str] | None = None,
    ) -> None:
        self._as_of = as_of
        self._views = dict(views)
        self._reasons = dict(reasons or {})

    @property
    def as_of(self) -> datetime:
        return self._as_of

    @property
    def targets(self) -> list[str]:
        """Targets that had been published by this date."""
        return sorted(self._views)

    def series(self, target: str) -> SeriesView:
        """Return one whole vintage, or raise NoVintageError if none was known yet."""
        if target in self._reasons:
            raise NoVintageError(self._reasons[target])
        if target not in self._views:
            raise NoVintageError(
                f"Nothing is stored for {target!r} that was known on {self._as_of.date()}. "
                f"Available: {', '.join(self.targets) or 'nothing'}."
            )
        return self._views[target]

    def manifest(self) -> dict[str, Any]:
        """Return exactly which data this set contains, with a fingerprint and source credits."""
        used = {
            name: {
                "series_id": view.vintage.series_id,
                "vintage_id": view.vintage.vintage_id,
                "known_from": view.vintage.known_from.isoformat(),
                "known_basis": view.vintage.known_basis,
                "definition_id": view.vintage.definition_id,
                "evidence": view.evidence,
                "history_from": view.history_from,
                "last_period": str(view.values.index[-1]),
                "content_sha256": view.vintage.content_sha256,
                "raw_sha256": view.vintage.raw_sha256,
            }
            for name, view in sorted(self._views.items())
        }
        body = {"as_of": self._as_of.isoformat(), "targets": used}
        text = json.dumps(body, sort_keys=True)
        return body | {
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "credits": sorted({v.attribution for v in self._views.values()}),
        }


def information_set(
    store: Store,
    catalogue: Catalogue,
    licences: LicenceBook,
    as_of: date | datetime,
    *,
    allow_assumed_release: bool = False,
) -> InformationSet:
    """Collect what was known at `as_of`. A date means the end of that day in UTC.

    With `allow_assumed_release`, a target with no vintage yet may be built by cutting back its
    first one. Such a view is labelled, and is never returned unless asked for.
    """
    reader = _Reader(store, catalogue, licences, cutoff(as_of))
    views: dict[str, SeriesView] = {}
    reasons: dict[str, str] = {}
    for target in catalogue.targets:
        missing = reader.not_loaded(target)
        if missing is not None:
            reasons[target.id] = (
                f"{target.id} comes from {missing} on {reader.moment.date()}, and that series is "
                "not loaded. An older source would be out of date, so nothing is returned."
            )
            continue
        view = reader.real(target)
        if view is None and allow_assumed_release:
            view = reader.assumed(target)
        if view is not None:
            views[target.id] = view
    return InformationSet(reader.moment, views, reasons)


@dataclass(frozen=True)
class _Reader:
    """Builds views for one moment, then is thrown away."""

    store: Store
    catalogue: Catalogue
    licences: LicenceBook
    moment: datetime

    def not_loaded(self, target: TargetSpec) -> str | None:
        """Name the series that should supply this target now, if an earlier one is loaded but it
        is not. Without this check the earlier one would be returned, years out of date.
        """
        today = self.moment.date()
        started = [s for s in target.segments if s.issued_from is None or s.issued_from <= today]
        if len(started) < 2 or self.store.earliest(started[-1].series) is not None:
            return None
        return started[-1].series

    def real(self, target: TargetSpec) -> SeriesView | None:
        """The newest vintage already known, from whichever segment supplies it."""
        found: list[tuple[VintageRecord, Segment]] = []
        for segment in target.segments:
            record = self.store.latest_known(
                segment.series, self.moment, segment.issued_from, segment.issued_to
            )
            if record is not None:
                found.append((record, segment))
        if not found:
            return None
        record, segment = max(found, key=lambda f: (f[0].issued_on, f[0].known_from))
        return self._view(target, record, segment, "vintage")

    def assumed(self, target: TargetSpec) -> SeriesView | None:
        """The first vintage, cut back to what a typical publication delay would have allowed."""
        days = target.assumed_delay_days
        segment = target.segments[0]
        record = self.store.earliest(segment.series, segment.issued_from, segment.issued_to)
        if days is None or record is None:
            return None
        last_day = (self.moment - timedelta(days=days)).date()
        view = self._view(target, record, segment, "assumed_release", last_day)
        if not view.values.notna().any():
            return None
        # Relabel only after the figures are read, because the store finds them by the real name.
        vintage_id = f"{record.vintage_id}, cut back {days} days"
        label = replace(record, vintage_id=vintage_id, known_basis="assumed_lag")
        return replace(view, vintage=label)

    def _view(
        self,
        target: TargetSpec,
        record: VintageRecord,
        segment: Segment,
        evidence: Evidence,
        last_day: date | None = None,
    ) -> SeriesView:
        spec = self.catalogue.series_spec(segment.series)
        policy = self.licences.require(spec.source, "estimate")
        values = self.store.values(record, spec.frequency)
        if segment.history_from is not None:
            start = pd.Period(segment.history_from, freq=spec.frequency)
            values = values[pd.PeriodIndex(values.index) >= start]
        if last_day is not None:
            ends = pd.PeriodIndex(values.index).end_time.normalize()
            values = values[ends <= pd.Timestamp(last_day)]
        return SeriesView(
            target=target.id,
            frequency=spec.frequency,
            vintage=record,
            evidence=evidence,
            history_from=segment.history_from,
            attribution=policy.attribution,
            _values=values,
        )
