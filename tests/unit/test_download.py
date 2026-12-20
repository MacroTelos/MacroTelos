from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

from macrotelos.core.errors import ConfigError, LicenceError, SourceBlockedError, SourceError
from macrotelos.data.download import Downloader
from macrotelos.data.licence import LicenceBook
from macrotelos.data.raw import RawArchive
from tests.conftest import NOW

OECD = "https://sdmx.oecd.org/public/rest/data/x"
ONS = "https://www.ons.gov.uk/economy/x/data"
Handler = Callable[[httpx.Request], httpx.Response]


class FakeTime:
    """A clock that only moves when something sleeps."""

    def __init__(self) -> None:
        self.now = NOW
        self.slept: list[float] = []

    def clock(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += timedelta(seconds=seconds)


def ok(_: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text="a,b\n1,2\n", headers={"content-type": "text/csv"})


def build(
    folder: Path, licences: LicenceBook, handler: Handler = ok, contact: str | None = None
) -> tuple[Downloader, RawArchive, FakeTime]:
    archive, fake = RawArchive(folder, licences), FakeTime()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    made = Downloader(client, archive, licences, contact, clock=fake.clock, sleep=fake.sleep)
    return made, archive, fake


def test_a_response_is_saved_before_anything_reads_it(tmp_path: Path, signed: LicenceBook) -> None:
    downloader, archive, _ = build(tmp_path, signed)
    saved = downloader.get("oecd", OECD, "p/1")
    assert archive.read(saved) == b"a,b\n1,2\n"
    assert (saved.request, saved.retrieved_at, saved.http_status) == (OECD, NOW, 200)


def test_no_request_is_sent_without_a_signature(tmp_path: Path, licences: LicenceBook) -> None:
    """Uses the policies exactly as committed. If one is signed, it must also allow storage."""

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"a request was sent to {request.url}")

    unsigned = LicenceBook(
        {s: licences.get(s).model_copy(update={"reviewed_by": None}) for s in licences.sources}
    )
    downloader, archive, _ = build(tmp_path, unsigned, refuse)
    for source, url in (("oecd", OECD), ("ons", ONS)):
        with pytest.raises(LicenceError, match="Nobody has signed"):
            downloader.get(source, url, "p/1")
    assert archive.artifacts() == []


def test_ons_needs_a_contact_page_which_is_sent_but_not_stored(
    tmp_path: Path, signed: LicenceBook
) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["user-agent"])
        return ok(request)

    with pytest.raises(ConfigError, match="MACROTELOS_CONTACT_URL"):
        build(tmp_path, signed, handler)[0].get("ons", ONS, "p/1")
    assert seen == []
    page = "https://example.org/my-project"
    build(tmp_path, signed, handler, page)[0].get("ons", ONS, "p/1")
    assert page in seen[0]
    assert "macrotelos" not in seen[0]
    for path in tmp_path.rglob("*"):
        assert not path.is_file() or b"example.org" not in path.read_bytes()


def test_only_approved_addresses_are_contacted(tmp_path: Path, signed: LicenceBook) -> None:
    downloader, archive, _ = build(tmp_path, signed)
    for url in ("https://evil.example/x", "http://sdmx.oecd.org/x"):
        with pytest.raises(SourceError, match="not an approved address"):
            downloader.get("oecd", url, "p/1")

    def redirect(request: httpx.Request) -> httpx.Response:
        if request.url.host == "sdmx.oecd.org":
            return httpx.Response(302, headers={"location": "https://evil.example/x"})
        return ok(request)

    with pytest.raises(SourceError, match=r"evil\.example"):
        build(tmp_path, signed, redirect)[0].get("oecd", OECD, "p/1")
    assert archive.artifacts() == []


def test_requests_are_spaced_out(tmp_path: Path, signed: LicenceBook) -> None:
    downloader, _, fake = build(tmp_path, signed)
    for i in range(3):
        downloader.get("oecd", f"{OECD}{i}", "p/1")
    assert fake.slept == [5.0, 5.0]


def test_the_hourly_limit_survives_a_restart(tmp_path: Path, signed: LicenceBook) -> None:
    def unique(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=str(request.url))

    for i in range(20):
        build(tmp_path, signed, unique)[0].get("oecd", f"{OECD}{i}", "p/1")
    with pytest.raises(LicenceError, match="20 requests an hour"):
        build(tmp_path, signed, unique)[0].get("oecd", f"{OECD}20", "p/1")


def test_it_waits_when_asked_and_then_succeeds(tmp_path: Path, signed: LicenceBook) -> None:
    answers = [httpx.Response(429, headers={"retry-after": "17"}), ok(httpx.Request("GET", OECD))]
    downloader, _, fake = build(tmp_path, signed, lambda _: answers.pop(0))
    downloader.get("oecd", OECD, "p/1")
    assert 17.0 in fake.slept


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(403), SourceBlockedError),
        (httpx.Response(429, headers={"retry-after": "3600"}), SourceBlockedError),
        (httpx.Response(429, headers={"retry-after": "soon"}), SourceBlockedError),
        (httpx.Response(200, html="<p>Are you human?</p>"), SourceBlockedError),
        (httpx.Response(500), SourceError),
    ],
)
def test_bad_answers_store_nothing(
    tmp_path: Path, signed: LicenceBook, response: httpx.Response, error: type[Exception]
) -> None:
    downloader, archive, _ = build(tmp_path, signed, lambda _: response)
    with pytest.raises(error):
        downloader.get("oecd", OECD, "p/1")
    assert archive.artifacts() == []


def test_a_broken_connection_is_reported(tmp_path: Path, signed: LicenceBook) -> None:
    def broken(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("too slow")

    with pytest.raises(SourceError, match="could not be reached"):
        build(tmp_path, signed, broken)[0].get("oecd", OECD, "p/1")
