import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import cast

import duckdb
import pytest

from macrotelos.core.errors import StoreUnavailableError
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.licence import LicenceBook
from macrotelos.data.records import RuleResult
from macrotelos.data.store import Store
from macrotelos.data.synthetic import synthetic_catalogue
from tests.conftest import artifact, make_vintage, smooth_index


def test_a_write_that_fails_halfway_leaves_nothing_behind(
    catalogue: Catalogue, licences: LicenceBook
) -> None:
    """The second load brings one new vintage, then one that already exists."""
    made_up = synthetic_catalogue(catalogue)
    spec = made_up.series_spec("synthetic.oecd.stes_rev.USA.M.CP")
    april = make_vintage(spec, date(2005, 4, 30), smooth_index("1975-01", "2005-02"))
    may = make_vintage(spec, date(2005, 5, 31), smooth_index("1975-01", "2005-03"))
    with Store(":memory:", licences) as store:
        store.append([artifact()], made_up.series, [april], [])
        before = store.table_hashes()
        with pytest.raises(duckdb.ConstraintException):
            store.append([artifact(sha="1" * 64)], made_up.series, [may, april], [])
        assert store.table_hashes() == before
        # The store still works afterwards.
        store.append([artifact(sha="1" * 64)], made_up.series, [may], [])
        assert [v.vintage_id for v in store.vintages(spec.id)] == ["ed:200504", "ed:200505"]


def test_an_error_in_our_own_code_halfway_is_undone_too(
    catalogue: Catalogue, licences: LicenceBook
) -> None:
    """DuckDB undoes its own errors. This one is ours, after the figures were already written."""
    made_up = synthetic_catalogue(catalogue)
    spec = made_up.series_spec("synthetic.oecd.stes_rev.USA.M.CP")
    april = make_vintage(spec, date(2005, 4, 30), smooth_index("1975-01", "2005-02"))
    broken = cast("RuleResult", None)
    with Store(":memory:", licences) as store:
        before = store.table_hashes()
        with pytest.raises(AttributeError):
            store.append([artifact()], made_up.series, [april], [("0" * 64, broken)])
        assert store.table_hashes() == before


def test_a_database_in_use_gives_a_plain_message(tmp_path: Path, licences: LicenceBook) -> None:
    path = tmp_path / "macrotelos.duckdb"
    hold = "import duckdb, sys; c = duckdb.connect(sys.argv[1]); print('held', flush=True); input()"
    with subprocess.Popen(  # noqa: S603 - our own Python and a fixed script
        [sys.executable, "-c", hold, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as other:
        assert other.stdout is not None
        assert other.stdout.readline() == "held\n"
        with pytest.raises(StoreUnavailableError, match="Another MacroTelos command") as caught:
            Store(path, licences)
        assert str(tmp_path) not in str(caught.value)
        other.communicate("\n")
    Store(path, licences).close()
