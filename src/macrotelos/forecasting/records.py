"""Stored forecasts. They can be added and read, but never changed or removed.

They live in their own database, apart from the published figures. Three things protect them: this
code has no way to update or delete a row, the key allows one forecast per origin, target, horizon
and model version, and each row carries a fingerprint that is checked whenever it is read.

This does not prove to anyone else *when* a forecast was made. Only publishing it can do that.
"""

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass, fields, replace
from datetime import UTC, date, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, Self

import duckdb
import pandas as pd

from macrotelos.core.errors import IntegrityError, RecordConflictError, StoreUnavailableError
from macrotelos.forecasting.origins import Kind

EVIDENCE = "pseudo_real_time_vintage"


@dataclass(frozen=True)
class Forecast:
    """One forecast, or the reason there is none.

    `centre`, `scale` and `df` describe a Student-t distribution in `unit`. Each interval is stored
    as well, so that a reader needs no formula.
    """

    evidence: str
    target: str
    model: str
    model_version: str
    origin: date
    horizon: int
    kind: Kind
    period: str
    status: Literal["made", "not_made"]
    reason: str
    settings: str
    unit: str
    code_sha256: str
    made_at: datetime
    steps: int | None = None
    centre: float | None = None
    scale: float | None = None
    df: int | None = None
    lower_50: float | None = None
    upper_50: float | None = None
    lower_80: float | None = None
    upper_80: float | None = None
    lower_95: float | None = None
    upper_95: float | None = None
    errors_used: int | None = None
    bridged: bool | None = None
    sample_first: str | None = None
    sample_last: str | None = None
    sample_figures: int | None = None
    series_id: str | None = None
    vintage_id: str | None = None
    known_from: datetime | None = None
    definition_id: str | None = None
    data_sha256: str | None = None
    credit: str | None = None
    # Added in step 2B, for models that estimate something. See `FitNotes` for what each one means.
    # Lists of dates are periods with a space between them.
    software: str | None = None
    parameters: str | None = None
    at_limit: bool | None = None
    weakly_identified: bool | None = None
    library_shortfall: float | None = None
    retried: bool | None = None
    refits: int | None = None
    refits_retried: int | None = None
    refits_failed: str | None = None
    carried: str | None = None
    unfitted: str | None = None

    @property
    def key(self) -> tuple[str, str, str, str, date, int]:
        return (
            self.evidence, self.target, self.model, self.model_version, self.origin, self.horizon
        )  # fmt: skip

    @property
    def fingerprint(self) -> str:
        """Hash every field. Floats are written out in full, so any change shows.

        The fields added in step 2B count only when at least one is filled in. Forecasts stored
        before they existed therefore keep the fingerprint they were stored with.
        """
        values = [
            v.astimezone(UTC).isoformat() if isinstance(v, datetime) else v for v in astuple(self)
        ]
        if all(v is None for v in values[-len(_ADDED) :]):
            values = values[: -len(_ADDED)]
        return hashlib.sha256(json.dumps(values, default=str).encode()).hexdigest()

    def says_the_same(self, other: "Forecast") -> bool:
        """Compare everything except when it was made, and by which code and library versions."""
        return self == replace(
            other, made_at=self.made_at, code_sha256=self.code_sha256, software=self.software
        )


_SCHEMA = """
CREATE TABLE IF NOT EXISTS forecast (
  evidence TEXT NOT NULL, target TEXT NOT NULL, model TEXT NOT NULL, model_version TEXT NOT NULL,
  origin DATE NOT NULL, horizon BIGINT NOT NULL CHECK (horizon >= 0), kind TEXT NOT NULL,
  period TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL, settings TEXT NOT NULL,
  unit TEXT NOT NULL, code_sha256 TEXT NOT NULL, made_at TIMESTAMPTZ NOT NULL, steps BIGINT,
  centre DOUBLE, scale DOUBLE, df BIGINT, lower_50 DOUBLE, upper_50 DOUBLE, lower_80 DOUBLE,
  upper_80 DOUBLE, lower_95 DOUBLE, upper_95 DOUBLE, errors_used BIGINT, bridged BOOLEAN,
  sample_first TEXT, sample_last TEXT, sample_figures BIGINT, series_id TEXT, vintage_id TEXT,
  known_from TIMESTAMPTZ, definition_id TEXT, data_sha256 TEXT, credit TEXT,
  record_sha256 TEXT NOT NULL,
  PRIMARY KEY (evidence, target, model, model_version, origin, horizon),
  CHECK ((status = 'made') = (centre IS NOT NULL AND reason = '')),
  CHECK (status IN ('made', 'not_made')));
"""
# Columns added in step 2B. A file written before then gains them, empty, when it is opened.
_ADDED = {
    "software": "TEXT", "parameters": "TEXT", "at_limit": "BOOLEAN",
    "weakly_identified": "BOOLEAN", "library_shortfall": "DOUBLE", "retried": "BOOLEAN",
    "refits": "BIGINT", "refits_retried": "BIGINT", "refits_failed": "TEXT", "carried": "TEXT",
    "unfitted": "TEXT",
}  # fmt: skip
_NAMES = tuple(f.name for f in fields(Forecast))
_NUMBERS = {
    "Float64": ("centre", "scale", "lower_50", "upper_50", "lower_80", "upper_80", "lower_95",
                "upper_95", "library_shortfall"),
    "Int64": ("steps", "df", "errors_used", "sample_figures", "refits", "refits_retried"),
    "boolean": ("bridged", "at_limit", "weakly_identified", "retried"),
}  # fmt: skip


class ForecastStore:
    """Add and read forecasts. Use `":memory:"` for a store that lives only in a test."""

    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._db = duckdb.connect(str(path))
        except duckdb.IOException as error:
            raise StoreUnavailableError(
                "The forecast database could not be opened. Another MacroTelos command may be "
                "using it. Wait for that to finish, then try again."
            ) from error
        self._db.execute("SET TimeZone = 'UTC'")
        self._db.execute(_SCHEMA)
        for name, kind in _ADDED.items():
            self._db.execute(f"ALTER TABLE forecast ADD COLUMN IF NOT EXISTS {name} {kind}")

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._db.close()

    def append(self, forecasts: Sequence[Forecast]) -> int:
        """Add forecasts and return how many were new. If any is refused, none is added.

        Making the same forecast again changes nothing. A *different* forecast under the same key
        is refused: a method whose numbers change needs a new version.
        """
        new = {f.key: f for f in forecasts}
        if len(new) != len(forecasts):
            raise RecordConflictError("the same forecast appears twice in one batch")
        for old in self.read(origins=sorted({f.origin for f in forecasts})):
            found = new.pop(old.key, None)
            if found is not None and not found.says_the_same(old):
                raise RecordConflictError(
                    f"{old.target} by {old.model} {old.model_version}, made for {old.origin} at "
                    f"horizon {old.horizon}, is already stored with different contents. Stored "
                    "forecasts are never replaced. If the method changed, raise its version."
                )
        if new:
            self._db.register("new_rows", _rows(new.values()))
            self._db.execute("INSERT INTO forecast BY NAME SELECT * FROM new_rows")
            self._db.unregister("new_rows")
        return len(new)

    def read(
        self, target: str | None = None, origins: Sequence[date] | None = None
    ) -> list[Forecast]:
        """Return stored forecasts in a fixed order, after checking each fingerprint."""
        where, values = ["true"], list[Any]()
        if target is not None:
            where.append("target = ?")
            values.append(target)
        if origins is not None:
            where.append("list_contains(?::DATE[], origin)")
            values.append(list(origins))
        rows = self._db.execute(
            f"SELECT {', '.join(_NAMES)}, record_sha256 FROM forecast "
            f"WHERE {' AND '.join(where)} ORDER BY target, model, model_version, origin, horizon",
            values,
        ).fetchall()
        found = []
        for *contents, stored in rows:
            forecast = Forecast(*contents)
            if forecast.fingerprint != stored:
                raise IntegrityError(
                    f"The stored forecast of {forecast.target} for {forecast.origin} no longer "
                    "matches its fingerprint. Something outside MacroTelos changed it."
                )
            found.append(forecast)
        return found


def _rows(forecasts: Iterable[Forecast]) -> pd.DataFrame:
    table = pd.DataFrame(
        [{n: getattr(f, n) for n in _NAMES} | {"record_sha256": f.fingerprint} for f in forecasts]
    )
    # Typed columns, so that an empty entry is stored as NULL and not as NaN.
    return table.astype({name: kind for kind, names in _NUMBERS.items() for name in names})
