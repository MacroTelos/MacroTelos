"""The database is disposable. The raw files are enough to make it again, exactly."""

from datetime import date
from pathlib import Path

import duckdb

from macrotelos.data.demo import load_demo
from macrotelos.data.pipeline import Workspace, rebuild
from macrotelos.data.store import Store
from tests.conftest import SMALL_WORLD


def test_rebuilding_from_raw_files_gives_the_same_database(
    full_demo: Workspace, tmp_path: Path
) -> None:
    with Store(tmp_path / "again.duckdb", full_demo.licences) as fresh:
        rebuild(full_demo, fresh)
        assert fresh.table_hashes() == full_demo.store.table_hashes()


def test_reopening_a_database_keeps_everything(small: Workspace) -> None:
    load_demo(small, SMALL_WORLD)
    hashes = small.store.table_hashes()
    path = small.data_dir / "macrotelos.duckdb"
    small.store.close()
    with Store(path, small.licences) as again:
        assert again.table_hashes() == hashes
        record = again.vintages("synthetic.oecd.stes_rev.USA.M.CP")[0]
        assert record.known_from.utcoffset() is not None


def test_hashes_notice_a_single_changed_figure(small: Workspace) -> None:
    load_demo(small, SMALL_WORLD)
    before = small.store.table_hashes()
    small.store.close()
    path = small.data_dir / "macrotelos.duckdb"
    with duckdb.connect(str(path)) as raw:
        raw.execute(
            "UPDATE observation SET value = value + 1e-9 WHERE rowid = "
            "(SELECT min(rowid) FROM observation WHERE value IS NOT NULL)"
        )
    with Store(path, small.licences) as changed:
        after = changed.table_hashes()
    assert {t for t in before if before[t] != after[t]} == {"observation"}


def test_the_same_question_always_has_the_same_answer(full_demo: Workspace) -> None:
    first, second = (full_demo.known_at(date(2012, 9, 30)).manifest() for _ in range(2))
    assert first == second
