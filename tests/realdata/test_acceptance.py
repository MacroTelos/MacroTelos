"""The criteria in docs/VALIDATION.md that need real data. Run after `macrotelos data fetch oecd`:

    uv run pytest -m realdata

Expected figures were worked out from the source files before this code existed. Editions after
December 2026 are ignored, so these tests keep passing as the store grows.
"""

from collections.abc import Iterator
from datetime import date, timedelta

import pandas as pd
import pytest

from macrotelos.core.config import load_settings
from macrotelos.data.pipeline import Workspace
from macrotelos.data.revisions import first_and_latest, summarise
from macrotelos.data.store import VintageRecord
from macrotelos.data.validate import comparable

pytestmark = pytest.mark.realdata
LAST = date(2026, 12, 31)
PREFIX = "oecd.stes_rev."


@pytest.fixture(scope="module")
def real() -> Iterator[Workspace]:
    settings = load_settings({})
    if not (settings.data_dir / "macrotelos.duckdb").exists():
        pytest.skip("no real data on this computer")
    with Workspace.open(settings) as workspace:
        if not workspace.store.vintages(f"{PREFIX}USA.M.CP"):
            pytest.skip("OECD data is not loaded")
        yield workspace


def editions(real: Workspace, series: str) -> list[VintageRecord]:
    return [r for r in real.store.vintages(PREFIX + series) if r.issued_on <= LAST]


def findings(real: Workspace, rule: str, since: str = "ed:000000") -> set[tuple[str, str, str]]:
    found = real.store.results(("note", "warn", "fail"))
    found = found[(found["rule_id"] == rule) & found["vintage_id"].between(since, "ed:202612")]
    return {
        (str(r.series_id).removeprefix(PREFIX), str(r.vintage_id), str(r.detail))
        for r in found.itertuples()
    }


def test_criteria_2_and_3_every_figure_and_gap(real: Workspace) -> None:
    figures = 0
    gaps: dict[tuple[str, str], int] = {}
    for spec in real.catalogue.for_source("oecd").values():
        name = spec.id.removeprefix(PREFIX)
        records = editions(real, name)
        assert len(records) == 335
        for record in records:
            values = real.store.values(record, spec.frequency)
            figures += int(values.notna().sum())
            for period in values.index[values.isna()]:
                key = (name, str(period))
                gaps[key] = gaps.get(key, 0) + 1
    assert figures == 901_946
    assert gaps == {("USA.M.CP", "2025-10"): 12, ("USA.M.UNEMP", "2025-10"): 12}


def test_criterion_4_only_two_changes_of_definition(real: Workspace) -> None:
    assert {(s, v) for s, v, _ in findings(real, "V11")} == {
        ("GBR.M.CP", "ed:200703"),
        ("GBR.M.CP", "ed:201806"),
    }


def test_criterion_5_uk_gdp_changes_units_once(real: Workspace) -> None:
    ((series, edition, detail),) = findings(real, "V10")
    assert (series, edition) == ("GBR.Q.B1GQ_Q", "ed:200209")
    assert "0.25 times" in detail


def test_criterion_6_shortened_histories(real: Workspace) -> None:
    found = findings(real, "V08", since="ed:200501")
    assert len(found) == 11
    short = {(s, v, d.rsplit("with ", 1)[1]) for s, v, d in found if "short" in d}
    assert short == {
        ("USA.Q.B1GQ_Q", "ed:200908", "58 figures"),
        ("GBR.Q.B1GQ_Q", "ed:201307", "65 figures"),
    }


def test_criterion_7_inflation_survives_the_new_base_year(real: Workspace) -> None:
    by_id = {r.vintage_id: r for r in editions(real, "USA.M.CP")}
    old, new = (real.store.values(by_id[v], "M") for v in ("ed:201809", "ed:201810"))
    assert (new / old).median() < 0.95
    change = (comparable(new, "index") - comparable(old, "index")).abs()
    assert change.median() < 0.1


@pytest.mark.parametrize(
    ("area", "start", "end", "expected"),
    [
        ("GBR", "2005Q1", "2019Q4", (60, 0.30, 0.29, 1.26, 6)),
        ("USA", "2005Q1", "2019Q4", (60, 0.49, 0.30, 1.22, 5)),
        ("GBR", "2022Q1", "2025Q4", (16, 0.19, 0.17, 0.64, 3)),
        ("USA", "2022Q1", "2025Q4", (16, 0.50, 0.15, 0.56, 2)),
    ],
)
def test_criterion_8_the_published_revision_table(
    real: Workspace, area: str, start: str, end: str, expected: tuple[float, ...]
) -> None:
    records = editions(real, f"{area}.Q.B1GQ_Q")
    table = first_and_latest((real.store.values(r, "Q") for r in records), "level")
    s = summarise(table, start, end)
    found = (s.periods, s.mean_first, s.mean_absolute_revision, s.largest_revision, s.sign_changes)
    assert found == pytest.approx(expected, abs=0.01)


def test_criterion_21_downloads_stay_under_the_limit(real: Workspace) -> None:
    times = [a.retrieved_at for a in real.archive.artifacts() if a.source == "oecd"]
    for start in times:
        assert sum(start <= t < start + timedelta(hours=1) for t in times) < 20


def test_31_march_2005_uses_the_march_edition_of_everything(real: Workspace) -> None:
    known = real.known_at(date(2005, 3, 31))
    assert known.targets == [
        "GBR.gdp",
        "GBR.unemployment",
        "USA.cpi",
        "USA.gdp",
        "USA.unemployment",
    ]
    for name in known.targets:
        view = known.series(name)
        assert view.vintage.vintage_id == "ed:200503"
        assert pd.PeriodIndex(view.values.index)[-1].end_time.date() <= date(2005, 3, 31)


@pytest.fixture
def with_ons(real: Workspace) -> Workspace:
    if not real.store.vintages("ons.mm23.D7BT"):
        pytest.skip("ONS data is not loaded")
    return real


def test_uk_inflation_moves_from_oecd_to_ons_without_a_jump(with_ons: Workspace) -> None:
    """The last OECD edition and the first ONS version used must describe the same index."""
    before = with_ons.known_at(date(2018, 5, 31)).series("GBR.cpi")
    after = with_ons.known_at(date(2018, 6, 30)).series("GBR.cpi")
    assert before.vintage.series_id == "oecd.stes_rev.GBR.M.CP"
    assert after.vintage.series_id == "ons.mm23.D7BT"
    assert before.vintage.definition_id == after.vintage.definition_id == "GBR.CPI"
    change = (comparable(after.values, "index") - comparable(before.values, "index")).abs()
    assert change.median() < 0.1


def test_uk_inflation_is_never_more_than_two_months_old(with_ons: Workspace) -> None:
    """ONS publishes a month's CPI in the middle of the next one, so month ends are never stale."""
    for month in pd.period_range("2018-06", "2026-11", freq="M"):
        day = month.end_time.date()
        view = with_ons.known_at(day).series("GBR.cpi")
        assert view.evidence == "vintage"
        last = pd.PeriodIndex(view.values.dropna().index)[-1]
        assert last in (month - 1, month - 2), f"{day}: last figure is for {last}"


def test_ons_published_twice_on_only_one_day(with_ons: Workspace) -> None:
    """On 19 January 2016 ONS published the same index again, on a new base year (2015 = 100).

    The store keeps both and answers with the first. Inflation is the same apart from rounding.
    """
    records = with_ons.store.vintages("ons.mm23.D7BT")
    assert len(records) >= 135
    days = [r.issued_on for r in records]
    assert {d for d in days if days.count(d) > 1} == {date(2016, 1, 19)}
    first, second = (r for r in records if r.issued_on == date(2016, 1, 19))
    assert (first.known_basis, second.known_basis) == ("publisher", "self_captured")
    rates = [comparable(with_ons.store.values(r, "M"), "index") for r in (first, second)]
    assert (rates[0] - rates[1]).abs().median() < 0.1
    chosen = with_ons.store.latest_known(first.series_id, first.known_from)
    assert chosen is not None
    assert chosen.vintage_id == first.vintage_id
