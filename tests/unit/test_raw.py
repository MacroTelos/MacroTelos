import gzip
from datetime import timedelta
from pathlib import Path

import pytest

from macrotelos.core.errors import IntegrityError
from macrotelos.data.licence import LicenceBook
from macrotelos.data.raw import RawArchive, RawArtifact, redact
from tests.conftest import NOW


def save(archive: RawArchive, body: bytes, minutes: int = 0) -> RawArtifact:
    return archive.save(
        body,
        source="synthetic",
        parser="p/1",
        request="https://user:pw@example.com/d?apikey=SECRET1&series=x&email=me@example.com",
        retrieved_at=NOW + timedelta(minutes=minutes),
    )


def test_bytes_come_back_unchanged(tmp_path: Path, licences: LicenceBook) -> None:
    archive = RawArchive(tmp_path, licences)
    body = bytes(range(256)) * 10
    assert archive.read(save(archive, body)) == body


def test_the_same_bytes_keep_their_first_record(tmp_path: Path, licences: LicenceBook) -> None:
    archive = RawArchive(tmp_path, licences)
    first = save(archive, b"same")
    assert save(archive, b"same", minutes=5) == first
    assert archive.artifacts() == [first]


def test_records_are_listed_oldest_first(tmp_path: Path, licences: LicenceBook) -> None:
    archive = RawArchive(tmp_path, licences)
    late, early = save(archive, b"b", minutes=9), save(archive, b"a", minutes=1)
    assert archive.artifacts() == [early, late]


def test_credentials_and_contacts_never_reach_the_disk(
    tmp_path: Path, licences: LicenceBook
) -> None:
    saved = save(RawArchive(tmp_path, licences), b"x")
    assert saved.request == "https://example.com/d?apikey=REDACTED&series=x&email=REDACTED"
    written = b"".join(p.read_bytes() for p in tmp_path.rglob("*.json"))
    for secret in (b"SECRET1", b"me@example.com", b"pw"):
        assert secret not in written


def test_redaction_leaves_ordinary_addresses_alone() -> None:
    url = "https://sdmx.oecd.org/public/rest/data/A,B@C,/USA+GBR.M.CP...?startPeriod=1955-01"
    assert redact(url) == url


def test_an_altered_file_is_detected(tmp_path: Path, licences: LicenceBook) -> None:
    archive = RawArchive(tmp_path, licences)
    saved = save(archive, b"original")
    path = next(tmp_path.rglob("*.gz"))
    path.write_bytes(gzip.compress(b"tampered"))
    with pytest.raises(IntegrityError, match="altered"):
        archive.read(saved)
    path.write_bytes(b"not gzip")
    with pytest.raises(IntegrityError, match="cannot be read"):
        archive.read(saved)
