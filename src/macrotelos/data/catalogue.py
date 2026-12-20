"""The series catalogue: what each series really measures, checked rather than taken from labels.

A *series* is what a source publishes. A *target* is what models may ask for. A target can draw on
more than one series, but it always has a single definition, and reading it returns one vintage.
"""

import re
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from macrotelos.core.errors import ConfigError
from macrotelos.core.periods import Frequency, month_end

Measure = Literal["index", "level", "rate"]
LevelBasis = Literal["index", "quarterly", "annual_rate", "percent"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Reference(_Strict):
    """The national series that proves a definition, and how closely it must agree."""

    source: str
    url: str
    already_a_rate: bool
    tolerance: float = Field(gt=0, description="percentage points")


class Definition(_Strict):
    """What a vintage measures, such as the UK Consumer Prices Index."""

    id: str
    description: str
    reference: Reference | None = None


class Span(_Strict):
    """The definition and units in force from a given edition month onwards."""

    issued_from: str = Field(pattern=r"^\d{4}-\d{2}$")
    definition: str
    level_basis: LevelBasis
    note: str = ""

    @property
    def starts(self) -> date:
        return date(int(self.issued_from[:4]), int(self.issued_from[5:]), 1)


class SeriesSpec(_Strict):
    """One published series."""

    id: str
    source: str
    source_key: str
    concept: str
    area: str
    frequency: Frequency
    unit: str
    seasonal_adj: Literal["SA", "NSA", "UNKNOWN"]
    temporal_kind: Literal["flow", "stock", "average", "end_of_period"]
    measure: Measure
    monthly_editions: bool
    min_history_years: int = Field(default=20, ge=1)
    max_lag: int = Field(ge=1, description="most periods the data may trail its edition")
    spans: tuple[Span, ...] = Field(min_length=1)

    @field_validator("spans")
    @classmethod
    def _in_order(cls, spans: tuple[Span, ...]) -> tuple[Span, ...]:
        starts = [s.starts for s in spans]
        if starts != sorted(set(starts)):
            raise ValueError("spans must be in date order without repeats")
        return spans

    def span_on(self, issued_on: date) -> Span:
        """Return the span covering an issue date. Dates before the first span use the first."""
        current = self.spans[0]
        for span in self.spans:
            if span.starts <= issued_on:
                current = span
        return current


class Segment(_Strict):
    """Which vintages of one series may serve a target, and how much of their history is sound."""

    series: str
    issued_from: date | None = None
    issued_to: date | None = None
    history_from: str | None = Field(default=None, pattern=r"^\d{4}-(\d{2}|Q[1-4])$")


class TargetSpec(_Strict):
    """Something a model may read."""

    id: str
    definition: str
    segments: tuple[Segment, ...] = Field(min_length=1)
    assumed_delay_days: int | None = Field(default=None, ge=0)


class Catalogue(_Strict):
    """Every definition, series and target."""

    definitions: tuple[Definition, ...]
    series: tuple[SeriesSpec, ...]
    targets: tuple[TargetSpec, ...]

    @model_validator(mode="after")
    def _is_consistent(self) -> "Catalogue":
        for kind, ids in (
            ("definition", [d.id for d in self.definitions]),
            ("series", [s.id for s in self.series]),
            ("target", [t.id for t in self.targets]),
        ):
            repeated = {i for i in ids if ids.count(i) > 1}
            if repeated:
                raise ValueError(f"repeated {kind}: {sorted(repeated)}")
        known = {d.id for d in self.definitions}
        series = {s.id: s for s in self.series}
        for spec in self.series:
            for span in spec.spans:
                if span.definition not in known:
                    raise ValueError(f"{spec.id} uses unknown definition {span.definition}")
        for target in self.targets:
            frequencies = set()
            for segment in target.segments:
                if segment.series not in series:
                    raise ValueError(f"{target.id} uses unknown series {segment.series}")
                spec = series[segment.series]
                frequencies.add(spec.frequency)
                used = _definitions_between(spec, segment.issued_from, segment.issued_to)
                if used != {target.definition}:
                    raise ValueError(
                        f"{target.id} must only use {target.definition}, but {spec.id} "
                        f"also supplies {sorted(used - {target.definition})} in that range"
                    )
            if len(frequencies) != 1:
                raise ValueError(f"{target.id} mixes frequencies")
        return self

    def series_spec(self, series_id: str) -> SeriesSpec:
        for spec in self.series:
            if spec.id == series_id:
                return spec
        raise ConfigError(f"{series_id} is not in the catalogue")

    def definition(self, definition_id: str) -> Definition:
        for definition in self.definitions:
            if definition.id == definition_id:
                return definition
        raise ConfigError(f"{definition_id} is not in the catalogue")

    def for_source(self, source: str) -> dict[str, SeriesSpec]:
        """Return the series of one source, keyed by the source's own code."""
        return {s.source_key: s for s in self.series if s.source == source}


def _definitions_between(spec: SeriesSpec, start: date | None, end: date | None) -> set[str]:
    used = set()
    for i, span in enumerate(spec.spans):
        span_end = spec.spans[i + 1].starts if i + 1 < len(spec.spans) else None
        begins_after_range = i > 0 and end is not None and span.starts > end
        ends_before_range = start is not None and span_end is not None and span_end <= start
        if not begins_after_range and not ends_before_range:
            used.add(span.definition)
    return used


def load_catalogue(path: Path) -> Catalogue:
    """Read and check the catalogue file."""
    try:
        return Catalogue.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, ValidationError, yaml.YAMLError) as error:
        raise ConfigError(f"{path} is not a valid catalogue: {error}") from error


def edition_end(edition: str) -> date:
    """Return the last day of an OECD edition month such as `200503`."""
    if not re.fullmatch(r"\d{4}(0[1-9]|1[0-2])", edition):
        raise ValueError(f"{edition!r} is not an edition month")
    return month_end(int(edition[:4]), int(edition[4:]))
