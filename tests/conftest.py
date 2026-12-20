"""Shared helpers. Every figure used in these tests is synthetic."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.periods import end_of_day
from macrotelos.data.catalogue import Catalogue, SeriesSpec, load_catalogue
from macrotelos.data.demo import load_demo, open_demo
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import Workspace
from macrotelos.data.raw import RawArtifact
from macrotelos.data.records import Vintage
from macrotelos.data.synthetic import SyntheticWorld

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
SMALL_WORLD = SyntheticWorld(first_year=1985, first_edition="2019-01", last_edition="2019-12")


@pytest.fixture(scope="session")
def catalogue() -> Catalogue:
    return load_catalogue(ROOT / "catalogue" / "series.yaml")


@pytest.fixture(scope="session")
def licences() -> LicenceBook:
    """The policies as committed."""
    return LicenceBook.load(ROOT / "policies")


@pytest.fixture(scope="session")
def signed(licences: LicenceBook) -> LicenceBook:
    """The same policies with a test signature, so that fake responses can pass through."""
    return LicenceBook(
        {
            s: licences.get(s).model_copy(
                update={"reviewed_by": "Test only", "reviewed_on": date(2026, 12, 20)}
            )
            for s in licences.sources
        }
    )


@pytest.fixture(scope="session")
def full_demo(
    catalogue: Catalogue, licences: LicenceBook, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Workspace]:
    """All 335 editions at full length. Tests must only read from it."""
    with open_demo(catalogue, licences, tmp_path_factory.mktemp("full"), in_memory=True) as space:
        load_demo(space, SyntheticWorld())
        yield space


@pytest.fixture
def small(catalogue: Catalogue, licences: LicenceBook, tmp_path: Path) -> Iterator[Workspace]:
    """An empty workspace for synthetic data."""
    with open_demo(catalogue, licences, tmp_path / "small") as space:
        yield space


def artifact(
    source: str = "synthetic", parser: str = "test/1", at: datetime = NOW, sha: str = "0" * 64
) -> RawArtifact:
    return RawArtifact(sha, source, parser, "ingest", "test://", at, 200, "", "batch")


def make_vintage(
    spec: SeriesSpec, issued_on: date, values: pd.Series, known_from: datetime | None = None
) -> Vintage:
    """Build a vintage by hand, defined as the catalogue says for its date."""
    span = spec.span_on(issued_on)
    return Vintage(
        series_id=spec.id,
        vintage_id=f"ed:{issued_on:%Y%m}",
        issued_on=issued_on,
        known_from=known_from or end_of_day(issued_on),
        known_precision="month",
        known_basis="month_end_rule",
        definition_id=span.definition,
        level_basis=span.level_basis,
        raw_sha256="0" * 64,
        values=values,
        flags=pd.Series("A", index=values.index, dtype=object),
    )


def smooth_index(start: str, end: str, growth: float = 0.002) -> pd.Series:
    """A price index that grows at a steady rate."""
    periods = pd.period_range(start, end, freq="M")
    return pd.Series(100 * np.exp(growth * np.arange(len(periods))), index=periods)


def edited(vintage: Vintage, **changes: float) -> Vintage:
    """Copy a vintage with some figures replaced, for example `edited(v, **{"2005-03": 1.0})`."""
    values = vintage.values.copy()
    labels = list(values.index.astype(str))
    for period, value in changes.items():
        values.iloc[labels.index(period)] = value
    return replace(vintage, values=values)
