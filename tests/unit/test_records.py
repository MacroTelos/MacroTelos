"""Stored forecasts can be added and read. They cannot be replaced, repeated or quietly edited."""

from dataclasses import fields, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pytest

from macrotelos.core.errors import IntegrityError, RecordConflictError, StoreUnavailableError
from macrotelos.forecasting.records import EVIDENCE, Forecast, ForecastStore

MADE = Forecast(
    evidence=EVIDENCE, target="USA.cpi", model="no_change", model_version="1",
    origin=date(2010, 6, 30), horizon=1, kind="forecast", period="2010-07", status="made",
    reason="", settings="{}", unit="percent", code_sha256="c" * 64,
    made_at=datetime(2026, 12, 20, 12, tzinfo=UTC), steps=3, centre=0.1 + 0.2, scale=1 / 3, df=7,
    lower_50=-1.0, upper_50=1.0, lower_80=-2.0, upper_80=2.0, lower_95=-3.0, upper_95=3.0,
    errors_used=99, bridged=False, sample_first="1960-01", sample_last="2010-04",
    sample_figures=604, series_id="s", vintage_id="ed:201006",
    known_from=datetime(2010, 6, 30, 23, 59, 59, 999999, tzinfo=UTC), definition_id="USA.CPI",
    data_sha256="d" * 64, credit="Test",
)  # fmt: skip
NOT_MADE = Forecast(
    evidence=EVIDENCE, target="GBR.cpi", model="no_change", model_version="1",
    origin=date(2005, 6, 30), horizon=0, kind="nowcast", period="2005-06", status="not_made",
    reason="no edition", settings="{}", unit="percent", code_sha256="c" * 64,
    made_at=datetime(2026, 12, 20, 12, tzinfo=UTC),
)  # fmt: skip


def test_a_record_comes_back_exactly(tmp_path: Path) -> None:
    path = tmp_path / "new" / "forecasts.duckdb"
    with ForecastStore(path) as store:
        assert store.append([MADE, NOT_MADE]) == 2
    with ForecastStore(path) as store:
        assert store.read() == [NOT_MADE, MADE]
        assert store.read("USA.cpi") == [MADE]
        assert store.read(origins=[date(2005, 6, 30)]) == [NOT_MADE]
        assert store.read("USA.cpi", [date(2005, 6, 30)]) == []


def test_making_the_same_forecast_again_changes_nothing() -> None:
    later = replace(MADE, made_at=MADE.made_at + timedelta(days=9), code_sha256="e" * 64)
    with ForecastStore(":memory:") as store:
        store.append([MADE])
        assert store.append([later, NOT_MADE]) == 1
        assert store.read("USA.cpi") == [MADE]  # the first one, with its first date


def test_a_different_forecast_cannot_take_its_place() -> None:
    with ForecastStore(":memory:") as store:
        store.append([MADE])
        changes: list[dict[str, Any]] = [
            {"centre": 0.3},
            {"data_sha256": "f" * 64},
            {"settings": '{"x": 1}'},
        ]
        for change in changes:
            with pytest.raises(RecordConflictError, match="never replaced"):
                store.append([NOT_MADE, replace(MADE, **change)])
        assert store.read() == [MADE]  # nothing from the refused batches was kept
        assert store.append([replace(MADE, model_version="2", centre=0.3)]) == 1


def test_a_batch_cannot_repeat_a_forecast() -> None:
    with ForecastStore(":memory:") as store:
        with pytest.raises(RecordConflictError, match="appears twice"):
            store.append([MADE, MADE])
        assert store.read() == []


def test_the_database_itself_refuses_a_repeat(tmp_path: Path) -> None:
    path = tmp_path / "f.duckdb"
    with ForecastStore(path) as store:
        store.append([MADE])
    with duckdb.connect(str(path)) as raw, pytest.raises(duckdb.ConstraintException):
        raw.execute("INSERT INTO forecast SELECT * FROM forecast")


def test_an_edit_from_outside_is_noticed(tmp_path: Path) -> None:
    for number, change in enumerate(
        ("centre = centre + 1e-15", "origin = '2010-07-31'", "made_at = '2010-06-30'")
    ):
        path = tmp_path / f"{number}.duckdb"
        with ForecastStore(path) as store:
            store.append([MADE])
        with duckdb.connect(str(path)) as raw:
            raw.execute(f"UPDATE forecast SET {change}")
        with ForecastStore(path) as store, pytest.raises(IntegrityError, match="fingerprint"):
            store.read()


def test_every_field_counts_towards_the_fingerprint() -> None:
    other: dict[type, Any] = {
        str: "other",
        int: 12345,
        float: 9.9,
        bool: True,
        date: date(1999, 1, 1),
        datetime: datetime(1999, 1, 1, tzinfo=UTC),
    }
    for field in fields(Forecast):
        value = getattr(MADE, field.name)
        changed: dict[str, Any] = {field.name: other[type(value)]}
        assert replace(MADE, **changed).fingerprint != MADE.fingerprint, field.name


def test_there_is_no_way_to_change_or_remove_a_record() -> None:
    assert {n for n in vars(ForecastStore) if not n.startswith("_")} == {"append", "read"}


def test_a_locked_database_gives_a_clear_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(path: str) -> None:
        raise duckdb.IOException("locked")

    monkeypatch.setattr(duckdb, "connect", refuse)
    with pytest.raises(StoreUnavailableError, match="using it"):
        ForecastStore(tmp_path / "f.duckdb")
