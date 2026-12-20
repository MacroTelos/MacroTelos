"""The vintage store: a local DuckDB file that is only ever added to.

Nothing here updates or deletes a row. Only `pipeline` writes, and only `information` reads figures
on behalf of models.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import duckdb
import numpy as np
import pandas as pd

from macrotelos.core.errors import StoreUnavailableError
from macrotelos.core.periods import Frequency, period_index
from macrotelos.data.catalogue import SeriesSpec
from macrotelos.data.licence import LicenceBook
from macrotelos.data.raw import RawArtifact
from macrotelos.data.records import RuleResult, Vintage

_SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_artifact (
  sha256 TEXT PRIMARY KEY, source TEXT NOT NULL, parser TEXT NOT NULL, request TEXT NOT NULL,
  retrieved_at TIMESTAMPTZ NOT NULL, http_status INTEGER NOT NULL, media_type TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS series (
  series_id TEXT PRIMARY KEY, source TEXT NOT NULL, source_key TEXT NOT NULL,
  concept TEXT NOT NULL, area TEXT NOT NULL, frequency TEXT NOT NULL, unit TEXT NOT NULL,
  seasonal_adj TEXT NOT NULL, temporal_kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vintage (
  series_id TEXT NOT NULL REFERENCES series, vintage_id TEXT NOT NULL,
  issued_on DATE NOT NULL, known_from TIMESTAMPTZ NOT NULL, known_precision TEXT NOT NULL,
  known_basis TEXT NOT NULL, definition_id TEXT NOT NULL, level_basis TEXT NOT NULL,
  history_status TEXT NOT NULL, content_sha256 TEXT NOT NULL,
  raw_sha256 TEXT NOT NULL REFERENCES raw_artifact, PRIMARY KEY (series_id, vintage_id));
CREATE TABLE IF NOT EXISTS observation (
  series_id TEXT NOT NULL, vintage_id TEXT NOT NULL, period INTEGER NOT NULL,
  period_start DATE NOT NULL, period_end DATE NOT NULL, value DOUBLE, status TEXT NOT NULL,
  source_flag TEXT NOT NULL,
  CHECK ((value IS NULL) = (status <> 'published')));
CREATE TABLE IF NOT EXISTS validation_result (
  raw_sha256 TEXT NOT NULL, rule_id TEXT NOT NULL, series_id TEXT, vintage_id TEXT,
  outcome TEXT NOT NULL, detail TEXT NOT NULL);
"""
TABLES = ("raw_artifact", "series", "vintage", "observation", "validation_result")


@dataclass(frozen=True)
class VintageRecord:
    """What the store knows about a vintage, without its figures."""

    series_id: str
    vintage_id: str
    issued_on: date
    known_from: datetime
    known_precision: str
    known_basis: str
    definition_id: str
    level_basis: str
    history_status: str
    content_sha256: str
    raw_sha256: str


_FIELDS = ", ".join(VintageRecord.__dataclass_fields__)


class Store:
    """Read and append vintages. Use `":memory:"` for a store that lives only in a test."""

    def __init__(self, path: Path | str, licences: LicenceBook) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._licences = licences
        try:
            self._db = duckdb.connect(str(path))
        except duckdb.IOException as error:
            raise StoreUnavailableError(
                "The database could not be opened. Another MacroTelos command may be using it. "
                "Wait for that to finish, then try again."
            ) from error
        self._db.execute("SET TimeZone = 'UTC'")
        self._db.execute(_SCHEMA)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def append(
        self,
        artifacts: Iterable[RawArtifact],
        specs: Iterable[SeriesSpec],
        vintages: Sequence[Vintage],
        results: Sequence[tuple[str, RuleResult]],
    ) -> None:
        """Add everything in one step. If any part fails, nothing is added.

        `results` pairs each check with the fingerprint of the raw file it looked at.
        """
        artifacts, specs = list(artifacts), list(specs)
        for source in {a.source for a in artifacts} | {s.source for s in specs}:
            self._licences.require(source, "store")
        self._db.execute("BEGIN")
        try:
            for a in artifacts:
                self._db.execute(
                    "INSERT INTO raw_artifact VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                    [a.sha256, a.source, a.parser, a.request, a.retrieved_at, a.http_status,
                     a.media_type],
                )  # fmt: skip
            for s in specs:
                self._db.execute(
                    "INSERT INTO series VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                    [s.id, s.source, s.source_key, s.concept, s.area, s.frequency, s.unit,
                     s.seasonal_adj, s.temporal_kind],
                )  # fmt: skip
            if vintages:
                self._insert("vintage", _vintage_rows(vintages))
                self._insert("observation", _observation_rows(vintages))
            if results:
                self._insert("validation_result", _result_rows(results))
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def vintages(self, series_id: str | None = None) -> list[VintageRecord]:
        """List stored vintages in order of issue."""
        where, values = ("WHERE series_id = ?", [series_id]) if series_id else ("", [])
        return self._records(f"{where} ORDER BY series_id, issued_on, known_from", values)

    def latest_known(
        self,
        series_id: str,
        at: datetime,
        issued_from: date | None = None,
        issued_to: date | None = None,
    ) -> VintageRecord | None:
        """Return the newest issue that was already known at a moment, or None.

        Issue date comes first. If an old edition is rewritten later, it must not replace a newer
        edition just because we saw the rewrite afterwards.
        """
        found = self._records(
            "WHERE series_id = ? AND known_from <= ? AND issued_on BETWEEN ? AND ? "
            "ORDER BY issued_on DESC, known_from DESC LIMIT 1",
            [series_id, at, issued_from or date.min, issued_to or date.max],
        )
        return found[0] if found else None

    def earliest(
        self,
        series_id: str,
        issued_from: date | None = None,
        issued_to: date | None = None,
    ) -> VintageRecord | None:
        """Return the first issue in a range of dates, or None."""
        found = self._records(
            "WHERE series_id = ? AND issued_on BETWEEN ? AND ? ORDER BY issued_on, known_from "
            "LIMIT 1",
            [series_id, issued_from or date.min, issued_to or date.max],
        )
        return found[0] if found else None

    def values(self, record: VintageRecord, frequency: Frequency) -> pd.Series:
        """Return all figures of one vintage. Uncollected periods are NaN."""
        return self._column(record, frequency, "value").astype(float)

    def load(self, record: VintageRecord, frequency: Frequency) -> Vintage:
        """Return a stored vintage with its figures, for comparison with new ones."""
        fields: dict[str, Any] = {
            name: getattr(record, name)
            for name in VintageRecord.__dataclass_fields__
            if name != "content_sha256"
        }
        flags = self._column(record, frequency, "source_flag").astype(object)
        return Vintage(**fields, values=self.values(record, frequency), flags=flags)

    def results(self, outcomes: Sequence[str] = ("note", "warn", "fail")) -> pd.DataFrame:
        """Return recorded checks with the given outcomes."""
        marks = ", ".join("?" for _ in outcomes)
        return self._db.execute(
            "SELECT rule_id, outcome, series_id, vintage_id, detail FROM validation_result "
            f"WHERE outcome IN ({marks}) ORDER BY series_id, vintage_id, rule_id, detail",
            list(outcomes),
        ).df()

    def summary(self) -> pd.DataFrame:
        """Return one row per series: how much is stored and how recent it is."""
        return self._db.execute(
            """
            SELECT s.series_id, s.source, count(DISTINCT v.vintage_id) AS vintages,
                   min(v.issued_on) AS first_issue, max(v.issued_on) AS last_issue,
                   count(o.value) AS figures, count(*) - count(o.value) AS gaps,
                   max(o.period_end) AS last_period, max(a.retrieved_at) AS retrieved_at
            FROM series s JOIN vintage v USING (series_id)
            JOIN raw_artifact a ON a.sha256 = v.raw_sha256
            JOIN observation o ON o.series_id = v.series_id AND o.vintage_id = v.vintage_id
            GROUP BY s.series_id, s.source ORDER BY s.series_id
            """
        ).df()

    def table_hashes(self) -> dict[str, str]:
        """Fingerprint every table, whatever order its rows were added in."""
        hashes = {}
        for table in TABLES:
            row = self._db.execute(
                "SELECT sha256(coalesce(string_agg(h, '' ORDER BY h), '')) "
                f"FROM (SELECT sha256(CAST(t AS VARCHAR)) AS h FROM {table} t)"
            ).fetchone()
            hashes[table] = str(row[0]) if row else ""
        return hashes

    def _column(self, record: VintageRecord, frequency: Frequency, column: str) -> pd.Series:
        rows = self._db.execute(
            f"SELECT period, {column} AS x FROM observation "
            "WHERE series_id = ? AND vintage_id = ? ORDER BY period",
            [record.series_id, record.vintage_id],
        ).df()
        index = period_index(rows["period"].to_numpy(dtype=np.int64), frequency)
        return pd.Series(rows["x"].to_numpy(), index=index)

    def _records(self, tail: str, values: list[Any]) -> list[VintageRecord]:
        rows = self._db.execute(f"SELECT {_FIELDS} FROM vintage {tail}", values).fetchall()
        return [VintageRecord(*row) for row in rows]

    def _insert(self, table: str, rows: pd.DataFrame) -> None:
        # No clean-up on failure: DuckDB refuses every command until `append` has undone the write,
        # and an error raised here would hide the real one.
        self._db.register("new_rows", rows)
        self._db.execute(f"INSERT INTO {table} BY NAME SELECT * FROM new_rows")
        self._db.unregister("new_rows")


def _vintage_rows(vintages: Sequence[Vintage]) -> pd.DataFrame:
    return pd.DataFrame(
        [{name: getattr(v, name) for name in VintageRecord.__dataclass_fields__} for v in vintages]
    )


def _observation_rows(vintages: Sequence[Vintage]) -> pd.DataFrame:
    parts = []
    for v in vintages:
        index = pd.PeriodIndex(v.values.index)
        numbers = v.values.to_numpy(dtype=float)
        parts.append(
            pd.DataFrame(
                {
                    "series_id": v.series_id,
                    "vintage_id": v.vintage_id,
                    "period": index.asi8,
                    "period_start": index.start_time,
                    "period_end": index.end_time.normalize(),
                    "value": numbers,
                    "status": np.where(np.isnan(numbers), "gap_unexplained", "published"),
                    "source_flag": v.flags.to_numpy(),
                }
            )
        )
    rows = pd.concat(parts, ignore_index=True)
    # DuckDB keeps NaN and NULL apart. A missing figure must be NULL.
    rows["value"] = rows["value"].astype("Float64").mask(rows["value"].isna())
    return rows


def _result_rows(results: Sequence[tuple[str, RuleResult]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "raw_sha256": sha,
                "rule_id": r.rule,
                "series_id": r.series_id,
                "vintage_id": r.vintage_id,
                "outcome": r.outcome,
                "detail": r.detail,
            }
            for sha, r in results
        ]
    )
