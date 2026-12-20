from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from macrotelos.core.errors import ConfigError, LicenceError
from macrotelos.data.licence import LicenceBook, Policy, Use
from macrotelos.data.pipeline import Workspace
from macrotelos.data.raw import RawArchive
from macrotelos.data.store import Store
from tests.conftest import NOW, artifact


def policy(**changes: object) -> Policy:
    fields: dict[str, object] = {
        "source": "x",
        "terms_url": "https://example.com/terms",
        "attribution": "X",
        "store": "allow",
        "reviewed_by": "A. Person",
        "reviewed_on": date(2026, 1, 1),
    }
    return Policy.model_validate(fields | changes)


def test_a_signed_permission_is_allowed() -> None:
    assert LicenceBook({"x": policy()}).require("x", "store").source == "x"


@pytest.mark.parametrize(
    "changes",
    [{"reviewed_by": None}, {"reviewed_by": "  "}, {"reviewed_on": None}],
)
def test_an_unsigned_policy_blocks_everything(changes: dict[str, object]) -> None:
    with pytest.raises(LicenceError, match="Nobody has signed"):
        LicenceBook({"x": policy(**changes)}).require("x", "store")


@pytest.mark.parametrize("permission", ["deny", "ask"])
def test_only_allow_means_yes(permission: str) -> None:
    with pytest.raises(LicenceError, match=f"store: {permission}"):
        LicenceBook({"x": policy(store=permission)}).require("x", "store")


@pytest.mark.parametrize("use", ["redistribute", "estimate", "llm_use"])
def test_a_permission_left_out_means_no(use: Use) -> None:
    with pytest.raises(LicenceError, match=f"{use}: deny"):
        LicenceBook({"x": policy()}).require("x", use)


def test_an_unknown_source_is_refused() -> None:
    with pytest.raises(LicenceError, match="no policy file"):
        LicenceBook({}).require("fred", "store")


def test_a_review_older_than_the_terms_is_invalid() -> None:
    with pytest.raises(ValidationError, match="must be repeated"):
        policy(terms_last_updated=date(2026, 6, 1))


def test_misspelt_fields_are_not_ignored(tmp_path: Path) -> None:
    (tmp_path / "x.yaml").write_text("source: x\nterms_url: u\nattribution: X\nstroe: allow\n")
    with pytest.raises(ConfigError, match="not a valid policy"):
        LicenceBook.load(tmp_path)


def test_file_name_must_match_the_source(tmp_path: Path) -> None:
    (tmp_path / "y.yaml").write_text("source: x\nterms_url: u\nattribution: X\n")
    with pytest.raises(ConfigError, match="names must match"):
        LicenceBook.load(tmp_path)


def test_unsigned_source_cannot_be_archived_or_stored(tmp_path: Path, small: Workspace) -> None:
    book = LicenceBook({"oecd": policy(source="oecd", reviewed_by=None)})
    with pytest.raises(LicenceError):
        RawArchive(tmp_path / "raw", book).save(
            b"x", source="oecd", parser="p", request="u", retrieved_at=NOW
        )
    assert not (tmp_path / "raw").exists()
    with Store(":memory:", book) as store:
        before = store.table_hashes()
        with pytest.raises(LicenceError):
            store.append([artifact("oecd")], small.catalogue.series, [], [])
        assert store.table_hashes() == before


def test_fred_has_no_policy_because_its_terms_forbid_storage(licences: LicenceBook) -> None:
    assert "fred" not in licences.sources
