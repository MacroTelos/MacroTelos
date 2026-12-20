"""Check that the live sources still look the way the parsers expect.

These tests send real requests, so they only run when asked for, and only for a signed source:

    uv run pytest -m contract --force-enable-socket
"""

import os
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from macrotelos.data.catalogue import Catalogue
from macrotelos.data.connectors import bls, oecd, ons
from macrotelos.data.download import Downloader
from macrotelos.data.licence import LicenceBook
from macrotelos.data.raw import RawArchive

pytestmark = pytest.mark.contract


@pytest.fixture
def downloader(licences: LicenceBook, tmp_path: Path) -> Iterator[Downloader]:
    contact = os.environ.get("MACROTELOS_CONTACT_URL")
    with httpx.Client(timeout=60) as client:
        yield Downloader(client, RawArchive(tmp_path, licences), licences, contact)


def skip_unless_signed(licences: LicenceBook, source: str) -> None:
    policy = licences.get(source)
    if not policy.signed:
        pytest.skip(f"policies/{source}.yaml is not signed")
    if policy.requires_contact and not os.environ.get("MACROTELOS_CONTACT_URL"):
        pytest.skip("MACROTELOS_CONTACT_URL is not set")


def test_oecd(
    downloader: Downloader, licences: LicenceBook, catalogue: Catalogue, tmp_path: Path
) -> None:
    skip_unless_signed(licences, "oecd")
    specs = catalogue.for_source("oecd")
    for url in oecd.urls(specs.values()):
        small = url.replace("startPeriod=1955-01", "startPeriod=2026-01")
        saved = downloader.get("oecd", small, oecd.PARSER)
        body = RawArchive(tmp_path, licences).read(saved)
        assert oecd.parse(body, saved, specs)


def test_ons(
    downloader: Downloader, licences: LicenceBook, catalogue: Catalogue, tmp_path: Path
) -> None:
    skip_unless_signed(licences, "ons")
    saved = downloader.get("ons", ons.current_url("D7BT"), ons.PARSER)
    body = RawArchive(tmp_path, licences).read(saved)
    assert len(ons.previous_urls(body)) >= 133
    assert ons.parse(body, saved, catalogue.for_source("ons"))


def test_bls(
    downloader: Downloader, licences: LicenceBook, catalogue: Catalogue, tmp_path: Path
) -> None:
    skip_unless_signed(licences, "bls")
    reference = catalogue.definition("USA.CPI").reference
    assert reference is not None
    saved = downloader.get("bls", reference.url, bls.PARSER, purpose="reference")
    assert len(bls.observations(RawArchive(tmp_path, licences).read(saved))) >= 12
