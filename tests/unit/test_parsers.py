import json
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.periods import end_of_day
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.connectors import bls, oecd, ons
from macrotelos.data.records import ValidationFailedError, Vintage
from tests.conftest import NOW, SMALL_WORLD, artifact

HEADER = "DATAFLOW,REF_AREA,FREQ,MEASURE,EDITION,TIME_PERIOD,OBS_VALUE,OBS_STATUS,BASE_PER\n"


def oecd_rows(*rows: str) -> bytes:
    return (HEADER + "".join(f"D,{r},\n" for r in rows)).encode()


def parse_oecd(catalogue: Catalogue, body: bytes, at: datetime = NOW) -> list[Vintage]:
    return oecd.parse(body, artifact(at=at), catalogue.for_source("oecd"))


def test_six_series_need_three_requests(catalogue: Catalogue) -> None:
    urls = oecd.urls(catalogue.for_source("oecd").values())
    assert len(urls) == 3
    assert any("/GBR+USA.M.CP...?" in u for u in urls)


def test_editions_become_separate_vintages(catalogue: Catalogue) -> None:
    body = oecd_rows(
        "USA,M,CP,200503,2005-02,101.5,E",
        "USA,M,CP,200503,2005-01,100.0,A",
        "USA,M,CP,200504,2005-01,100.1,A",
        "GBR,M,CP,200503,2005-01,90.0,A",
    )
    found = parse_oecd(catalogue, body)
    assert [(v.series_id[-8:], v.vintage_id) for v in found] == [
        ("GBR.M.CP", "ed:200503"),
        ("USA.M.CP", "ed:200503"),
        ("USA.M.CP", "ed:200504"),
    ]
    march = found[1]
    assert march.values.tolist() == [100.0, 101.5]
    assert march.flags.tolist() == ["A", "E"]
    assert march.known_from == end_of_day(date(2005, 3, 31))
    assert march.known_basis == "month_end_rule"


def test_a_month_the_source_left_out_becomes_an_empty_row(catalogue: Catalogue) -> None:
    body = oecd_rows("USA,M,CP,202601,2025-09,10,A", "USA,M,CP,202601,2025-11,11,A")
    values = parse_oecd(catalogue, body)[0].values
    assert [str(p) for p in values.index] == ["2025-09", "2025-10", "2025-11"]
    assert np.isnan(values.iloc[1])


def test_the_current_edition_is_known_from_when_we_saw_it(catalogue: Catalogue) -> None:
    seen = datetime(2026, 12, 9, 8, tzinfo=UTC)
    vintage = parse_oecd(catalogue, oecd_rows("USA,M,CP,202612,2026-10,1,A"), at=seen)[0]
    assert (vintage.known_from, vintage.known_basis) == (seen, "self_captured")


@pytest.mark.parametrize(
    ("body", "rule"),
    [
        (b"", "V01"),
        (b"\xff\xfe\x00", "V01"),
        (b"REF_AREA,FREQ\nUSA,M\n", "V01"),
        (HEADER.encode(), "V01"),
        (oecd_rows("FRA,M,CP,200503,2005-01,1,A"), "V01"),
        (oecd_rows("USA,M,CP,200513,2005-01,1,A"), "V01"),
        (oecd_rows("USA,M,CP,200503,2005-Q1,1,A"), "V01"),
        (oecd_rows(*["USA,M,CP,200503,2005-01,1,A"] * 2), "V02"),
        (oecd_rows("USA,M,CP,200503,2005-01,n/a,A"), "V03"),
        (oecd_rows("USA,M,CP,200503,2005-01,inf,A"), "V03"),
        (oecd_rows("USA,M,CP,200503,2005-01,,A"), "V03"),
        (oecd_rows("USA,M,CP,200503,2005-01,1,Z"), "V04"),
    ],
)
def test_unreadable_oecd_files_are_refused(catalogue: Catalogue, body: bytes, rule: str) -> None:
    with pytest.raises(ValidationFailedError) as caught:
        parse_oecd(catalogue, body)
    assert [(r.rule, r.outcome) for r in caught.value.results] == [(rule, "fail")]


def ons_file(release: str, code: str = "D7BT", **changes: object) -> bytes:
    body: dict[str, object] = {
        "description": {"cdid": code, "releaseDate": release},
        "months": [{"date": "2020 JUL", "value": "109.2"}, {"date": "2020 AUG", "value": "108.8"}],
        "versions": [{"uri": "/economy/x/previous/v1", "updateDate": "2020-10-21T00:00:00.000Z"}],
    }
    return json.dumps(body | changes).encode()


def test_ons_release_date_is_read_in_uk_time(catalogue: Catalogue) -> None:
    """Version 60 of the real series was published on 16 September 2020.

    The file says 23:00 UTC on the 15th. The website lists 21 October, when it was replaced.
    """
    body = ons_file("2020-09-15T23:00:00.000Z")
    vintage = ons.parse(body, artifact(), catalogue.for_source("ons"))[0]
    assert vintage.issued_on == date(2020, 9, 16)
    assert vintage.known_from == end_of_day(date(2020, 9, 16))
    assert vintage.vintage_id == "rel:2020-09-16"
    assert vintage.values.tolist() == [109.2, 108.8]


def test_ons_winter_dates_are_unchanged() -> None:
    assert ons.release_day(ons_file("2026-12-16T00:00:00.000Z")) == date(2026, 12, 16)


def test_ons_earlier_versions_are_listed() -> None:
    body = ons_file("2026-12-16T00:00:00.000Z")
    assert ons.previous_urls(body) == ["https://www.ons.gov.uk/economy/x/previous/v1/data"]


@pytest.mark.parametrize(
    ("body", "rule"),
    [
        (b"<html>", "V01"),
        (b"{}", "V01"),
        (ons_file("2020-09-15T23:00:00.000Z", code="ZZZZ"), "V01"),
        (ons_file("2020-09-15T23:00:00.000Z", months=[]), "V01"),
        (ons_file("2020-09-15T23:00:00.000Z", months=[{"date": "2020 JUL", "value": "x"}]), "V01"),
        (
            ons_file("2020-09-15T23:00:00.000Z", months=[{"date": "2020 JUL", "value": "1"}] * 2),
            "V02",
        ),
    ],
)
def test_unreadable_ons_files_are_refused(catalogue: Catalogue, body: bytes, rule: str) -> None:
    with pytest.raises(ValidationFailedError) as caught:
        ons.parse(body, artifact(), catalogue.for_source("ons"))
    assert caught.value.results[0].rule == rule


def test_ons_quarters_can_be_read() -> None:
    quarters = [{"date": "2020 Q2", "value": "-20.0"}, {"date": "2020 Q1", "value": "-2.5"}]
    body = ons_file("2020-09-15T23:00:00.000Z", quarters=quarters)
    values = ons.observations(body, "Q")
    assert values.tolist() == [-2.5, -20.0]
    assert values.index[0] == pd.Period("2020Q1", "Q")


def bls_file(*rows: tuple[str, str, str]) -> bytes:
    data = [{"year": y, "period": p, "value": v} for y, p, v in rows]
    return json.dumps({"Results": {"series": [{"data": data}]}}).encode()


def test_bls_dash_means_never_collected() -> None:
    body = bls_file(
        ("2025", "M13", "9"), ("2025", "M11", "3"), ("2025", "M10", "-"), ("2025", "M09", "1")
    )
    values = bls.observations(body)
    assert [str(p) for p in values.index] == ["2025-09", "2025-10", "2025-11"]
    assert np.isnan(values.iloc[1])


@pytest.mark.parametrize("body", [b"x", b"{}", bls_file(), bls_file(("2025", "M09", "x"))])
def test_unreadable_bls_files_are_refused(body: bytes) -> None:
    with pytest.raises(ValidationFailedError, match="V01"):
        bls.observations(body)


def test_synthetic_files_are_repeatable_and_marked() -> None:
    files = SMALL_WORLD.oecd_files()
    assert files == SMALL_WORLD.oecd_files()
    rows = files["CPI"].decode().splitlines()[1:]
    assert all(r.startswith("SYNTHETIC,") for r in rows)
