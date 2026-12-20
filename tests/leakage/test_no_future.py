"""A forecaster must not be able to see the future, by accident or otherwise."""

import dataclasses
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from macrotelos.core.errors import NoVintageError
from macrotelos.core.periods import cutoff, month_end
from macrotelos.data.information import InformationSet
from macrotelos.data.pipeline import Workspace
from tests.conftest import make_vintage, smooth_index

US_PRICES = "synthetic.oecd.stes_rev.USA.M.CP"


def test_31_march_2005_returns_the_march_edition(full_demo: Workspace) -> None:
    view = full_demo.known_at(date(2005, 3, 31)).series("USA.cpi")
    assert view.vintage.vintage_id == "ed:200503"
    before = full_demo.known_at(date(2005, 3, 30)).series("USA.cpi")
    assert before.vintage.vintage_id == "ed:200502"


def test_nothing_returned_was_unknown_at_the_time(full_demo: Workspace) -> None:
    for year in range(1999, 2027):
        for month in (3, 8, 12):
            when = month_end(year, month)
            for name in (known := full_demo.known_at(when)).targets:
                view = known.series(name)
                assert view.vintage.known_from <= cutoff(when)
                assert view.evidence == "vintage"
                assert pd.PeriodIndex(view.values.index)[-1].end_time.date() <= when


def test_a_planted_future_value_is_never_seen(small: Workspace) -> None:
    """Store a later vintage holding an absurd value. Earlier dates must not react to it."""
    spec = small.catalogue.series_spec(US_PRICES)
    honest = make_vintage(spec, date(2019, 3, 31), smooth_index("1985-01", "2019-01"))
    poison = make_vintage(spec, date(2019, 4, 30), smooth_index("1985-01", "2019-02") * 0 + 999.0)
    saved = small.archive.save(
        b"x", source="synthetic", parser="t/1", request="t://", retrieved_at=datetime.now(UTC)
    )
    vintages = [dataclasses.replace(v, raw_sha256=saved.sha256) for v in (honest, poison)]
    small.store.append([saved], small.catalogue.series, vintages, [])
    day = date(2019, 3, 31)
    while day < date(2019, 4, 30):
        assert 999.0 not in set(small.known_at(day).series("USA.cpi").values)
        day += timedelta(days=1)
    assert 999.0 in set(small.known_at(date(2019, 4, 30)).series("USA.cpi").values)


def test_an_information_set_has_no_way_back_to_the_store(full_demo: Workspace) -> None:
    known = full_demo.known_at(date(2010, 6, 30))
    seen: list[object] = [known]
    for item in seen:
        for value in vars(item).values() if hasattr(item, "__dict__") else ():
            assert "store" not in type(value).__module__ or dataclasses.is_dataclass(value)
            assert type(value).__name__ not in {"Store", "DuckDBPyConnection", "Workspace"}
    assert not any(hasattr(known, name) for name in ("store", "connection", "refresh"))


def test_changing_a_result_does_not_change_the_next_one(full_demo: Workspace) -> None:
    known = full_demo.known_at(date(2010, 6, 30))
    first = known.series("USA.cpi").values
    first.iloc[:] = 0.0
    assert (known.series("USA.cpi").values > 0).all()


def uk_prices(space: Workspace, when: date, *, assume: bool = False) -> InformationSet:
    return space.known_at(when, allow_assumed_release=assume)


def test_uk_inflation_before_march_2007_is_refused_unless_asked(full_demo: Workspace) -> None:
    """The figures sold as CPI before then are RPI, so there is no real vintage to give."""
    with pytest.raises(NoVintageError, match=r"GBR\.cpi"):
        uk_prices(full_demo, date(2005, 3, 31)).series("GBR.cpi")
    view = uk_prices(full_demo, date(2005, 3, 31), assume=True).series("GBR.cpi")
    assert view.evidence == "assumed_release"
    assert view.vintage.vintage_id == "ed:200703, cut back 31 days"
    assert view.vintage.known_basis == "assumed_lag"
    assert view.vintage.definition_id == "GBR.CPI"
    delay = next(t for t in full_demo.catalogue.targets if t.id == "GBR.cpi").assumed_delay_days
    assert delay is not None
    last = pd.PeriodIndex(view.values.index)[-1].end_time.date()
    assert last <= date(2005, 3, 31) - timedelta(days=delay)


def test_uk_inflation_keeps_one_definition_for_ever(full_demo: Workspace) -> None:
    switch = {
        date(2007, 2, 28): None,
        date(2007, 3, 31): "ed:200703",
        date(2018, 5, 31): "ed:201805",
        date(2018, 6, 30): "rel:2018-06-16",
        date(2026, 12, 20): "rel:2026-12-16",
    }
    for when, vintage_id in switch.items():
        known = uk_prices(full_demo, when)
        if vintage_id is None:
            assert "GBR.cpi" not in known.targets
            continue
        view = known.series("GBR.cpi")
        assert view.vintage.vintage_id == vintage_id
        assert view.vintage.definition_id == "GBR.CPI"
        assert pd.PeriodIndex(view.values.index)[0] == pd.Period("1988-01", "M")


def test_the_manifest_lists_exactly_what_was_used(full_demo: Workspace) -> None:
    known = full_demo.known_at(date(2015, 5, 31))
    manifest = known.manifest()
    assert list(manifest["targets"]) == known.targets
    for name, row in manifest["targets"].items():
        view = known.series(name)
        assert row["vintage_id"] == view.vintage.vintage_id
        assert row["content_sha256"] == view.vintage.content_sha256
        assert row["last_period"] == str(view.values.index[-1])
        assert row["evidence"] == "vintage"
    assert manifest["credits"] == ["SYNTHETIC DATA made by MacroTelos. Not real statistics."]
    other = full_demo.known_at(date(2015, 6, 30)).manifest()
    assert manifest["sha256"] != other["sha256"]


def test_stale_uk_inflation_is_refused_when_ons_is_not_loaded(small: Workspace) -> None:
    """OECD stops supplying CPI in May 2018. Its last edition must not stand in for later ones."""
    spec = small.catalogue.series_spec("synthetic.oecd.stes_rev.GBR.M.CP")
    last = make_vintage(spec, date(2018, 5, 31), smooth_index("1985-01", "2018-03"))
    saved = small.archive.save(
        b"x", source="synthetic", parser="t/1", request="t://", retrieved_at=datetime.now(UTC)
    )
    vintage = dataclasses.replace(last, raw_sha256=saved.sha256)
    small.store.append([saved], small.catalogue.series, [vintage], [])
    assert small.known_at(date(2018, 5, 31)).series("GBR.cpi").vintage.vintage_id == "ed:201805"
    later = small.known_at(date(2026, 12, 20))
    assert "GBR.cpi" not in later.targets
    with pytest.raises(NoVintageError, match=r"synthetic\.ons\.mm23\.D7BT.*not loaded"):
        later.series("GBR.cpi")


def test_uk_unemployment_starts_where_it_matches_ons(full_demo: Workspace) -> None:
    for when in (date(2005, 3, 31), date(2026, 12, 20)):
        values = full_demo.known_at(when).series("GBR.unemployment").values
        assert pd.PeriodIndex(values.index)[0] == pd.Period("1992-04", "M")
