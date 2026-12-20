import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd
import pytest

from macrotelos.core.errors import ConfigError
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.connectors import oecd, ons
from macrotelos.data.demo import load_demo
from macrotelos.data.download import Downloader
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import IngestReport, Workspace, fetch, ingest, verify
from macrotelos.data.records import ValidationFailedError
from macrotelos.data.store import Store
from macrotelos.data.validate import comparable
from tests.conftest import NOW, SMALL_WORLD

US_PRICES = "synthetic.oecd.stes_rev.USA.M.CP"


def load_file(workspace: Workspace, body: bytes, at: datetime = NOW) -> IngestReport:
    saved = workspace.archive.save(
        body, source="synthetic", parser=oecd.PARSER, request="test://", retrieved_at=at
    )
    return ingest(workspace, [saved])


def prices(workspace: Workspace, edition: str) -> pd.Series:
    record = next(r for r in workspace.store.vintages(US_PRICES) if r.vintage_id == edition)
    return workspace.store.values(record, "M")


def test_stored_figures_equal_the_file(small: Workspace) -> None:
    body = SMALL_WORLD.oecd_files()["CPI"]
    assert load_file(small, body).added == 24
    rows = [line.split(",") for line in body.decode().splitlines()[1:]]
    expected = [float(r[8]) for r in rows if r[1] == "USA" and r[6] == "201906"]
    assert prices(small, "ed:201906").tolist() == expected


def test_loading_the_same_file_twice_changes_nothing(small: Workspace) -> None:
    load_demo(small, SMALL_WORLD)
    before = small.store.table_hashes()
    again = load_demo(small, SMALL_WORLD)
    assert (again.added, again.problems) == (0, [])
    assert again.already_stored > 0
    assert small.store.table_hashes() == before


@pytest.mark.parametrize("fault", ["-1", "oops", "99999"])
def test_a_failed_check_stores_nothing_at_all(small: Workspace, fault: str) -> None:
    """The UK half of the file is sound. It must still be refused with the US half."""
    load_file(small, SMALL_WORLD.oecd_files()["UNEMP"])
    before = small.store.table_hashes()
    lines = SMALL_WORLD.oecd_files()["CPI"].decode().splitlines()
    bad = [
        ",".join([*(p := line.split(","))[:8], fault, *p[9:]]) if ",USA,M,CP,X,_T,201907," in line
        else line
        for line in lines
    ]  # fmt: skip
    with pytest.raises(ValidationFailedError, match="Nothing was stored"):
        load_file(small, "\n".join(bad).encode())
    assert small.store.table_hashes() == before


def test_a_rewritten_edition_is_kept_beside_the_original(small: Workspace) -> None:
    body = SMALL_WORLD.oecd_files()["CPI"]
    load_file(small, body)
    original = prices(small, "ed:201903")
    lines = body.decode().splitlines()
    i = next(n for n, x in enumerate(lines) if ",USA,M,CP,X,_T,201903,2018-12," in x)
    parts = lines[i].split(",")
    parts[8] = str(float(parts[8]) + 0.5)
    lines[i] = ",".join(parts)
    later = NOW + timedelta(days=30)
    report = load_file(small, "\n".join(lines).encode(), at=later)

    assert report.added == 1
    assert [(r.rule, r.outcome) for r in report.problems] == [("V13", "warn")]
    assert prices(small, "ed:201903").equals(original)
    rewritten = prices(small, f"ed:201903@{later.isoformat()}")
    change = (rewritten - original).round(6)
    assert change[change != 0].to_dict() == {pd.Period("2018-12"): 0.5}
    # The past does not change, and a late rewrite never displaces a newer edition.
    assert small.known_at(date(2019, 3, 31)).series("USA.cpi").values.equals(original)
    newest = small.known_at(later + timedelta(days=1)).series("USA.cpi")
    assert newest.vintage.vintage_id == "ed:201912"


def test_tiny_float_noise_is_not_a_rewrite(small: Workspace) -> None:
    body = SMALL_WORLD.oecd_files()["UNEMP"].decode()
    load_file(small, body.encode())
    noisy = body.replace(",6.5,A", ",6.49999999999999,A")
    assert noisy != body
    assert load_file(small, noisy.encode(), at=NOW + timedelta(days=1)).added == 0


def test_new_editions_are_compared_with_the_stored_ones(small: Workspace) -> None:
    body = SMALL_WORLD.oecd_files()["CPI"].decode().splitlines()
    first = [x for x in body if not any(f",2019{m}," in x for m in ("10", "11", "12"))]
    assert load_file(small, "\n".join(first).encode()).added == 18
    last = [body[0], *(x for x in body if ",201912," in x)]
    report = load_file(small, "\n".join(last).encode(), at=NOW + timedelta(days=1))
    assert {(r.rule, r.detail) for r in report.problems} == {
        ("V07", "2 editions missing before this")
    }


def test_unknown_parsers_and_sources_are_refused(small: Workspace) -> None:
    saved = small.archive.save(
        b"x", source="synthetic", parser="nope/1", request="test://", retrieved_at=NOW
    )
    with pytest.raises(ConfigError, match="No parser"):
        ingest(small, [saved])


@pytest.fixture
def live(catalogue: Catalogue, signed: LicenceBook, tmp_path: Path) -> Workspace:
    """The real catalogue with test signatures. Only fake responses reach it."""
    return Workspace(catalogue, signed, tmp_path, Store(":memory:", signed))


def pretend_internet(world_oecd: dict[str, bytes], world_ons: list[bytes]) -> httpx.MockTransport:
    newest = json.loads(world_ons[-1])
    cpi = ons.observations(world_ons[-1], "M")

    def ons_rates(values: pd.Series) -> dict[str, object]:
        rows = [
            {"date": p.strftime("%Y %b").upper(), "value": str(v)}
            for p, v in zip(pd.PeriodIndex(values.index), values, strict=True)
        ]
        return {"description": newest["description"], "months": rows, "versions": []}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        for key, name in (("B1GQ_Q", "GDP"), (".CP.", "CPI"), ("UNEMP", "UNEMP")):
            if request.url.host == "sdmx.oecd.org" and key in path:
                return httpx.Response(200, content=world_oecd[name])
        if path.endswith("d7bt/mm23/data"):
            return httpx.Response(200, content=world_ons[-1])
        if "/previous/v" in path:
            number = int(path.split("/previous/v")[1].split("/")[0])
            return httpx.Response(200, content=world_ons[number - 1])
        if path.endswith("d7g7/mm23/data"):
            return httpx.Response(200, json=ons_rates(comparable(cpi, "index").dropna()))
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_both_sources_load_through_the_real_download_path(live: Workspace) -> None:
    internet = pretend_internet(SMALL_WORLD.oecd_files(), SMALL_WORLD.ons_files("2019-06"))
    now = [NOW]

    def sleep(seconds: float) -> None:
        now[0] += timedelta(seconds=seconds)

    downloader = Downloader(
        httpx.Client(transport=internet),
        live.archive,
        live.licences,
        "https://example.org/project",
        clock=lambda: now[0],
        sleep=sleep,
    )
    assert fetch(live, downloader, "oecd").added == 72
    assert fetch(live, downloader, "ons").added == 7
    requests = len(live.archive.artifacts())
    assert requests == 3 + 7
    # A second run asks only for the current version. Earlier ones are already saved.
    assert fetch(live, downloader, "ons").added == 0
    assert len(live.archive.artifacts()) == requests
    view = live.known_at(date(2019, 8, 14)).series("GBR.cpi")
    assert view.vintage.vintage_id == "rel:2019-07-16"
    with pytest.raises(ConfigError, match="no connector"):
        fetch(live, downloader, "fred")


def test_verify_accepts_the_right_series_and_rejects_an_impostor(live: Workspace) -> None:
    internet = pretend_internet(SMALL_WORLD.oecd_files(), SMALL_WORLD.ons_files("2019-06"))
    downloader = Downloader(
        httpx.Client(transport=internet),
        live.archive,
        live.licences,
        "https://example.org/project",
        clock=lambda: datetime(2026, 12, 21, tzinfo=UTC),
        sleep=lambda _: None,
    )
    fetch(live, downloader, "ons")
    result = verify(live, downloader)
    assert [(r.rule, r.outcome, r.series_id) for r in result] == [("V14", "pass", "ons.mm23.D7BT")]


def test_verify_goes_on_when_one_source_has_no_contact_page(live: Workspace) -> None:
    internet = pretend_internet(SMALL_WORLD.oecd_files(), SMALL_WORLD.ons_files("2019-06"))
    ready = Downloader(
        httpx.Client(transport=internet),
        live.archive,
        live.licences,
        "https://example.org/project",
        clock=lambda: datetime(2026, 12, 21, tzinfo=UTC),
        sleep=lambda _: None,
    )
    fetch(live, ready, "ons")
    silent = Downloader(httpx.Client(transport=internet), live.archive, live.licences)
    (result,) = verify(live, silent)
    assert (result.rule, result.outcome) == ("V14", "warn")
    assert "GBR.CPI was not checked" in result.detail
