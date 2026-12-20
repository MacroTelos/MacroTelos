"""`as_of` is checked against a slow, obvious version of itself on thousands of random histories."""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from macrotelos.core.periods import cutoff, end_of_day
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.information import information_set
from macrotelos.data.licence import LicenceBook
from macrotelos.data.store import Store
from macrotelos.data.synthetic import synthetic_catalogue
from tests.conftest import artifact, make_vintage

TARGET = "USA.cpi"
SERIES = "synthetic.oecd.stes_rev.USA.M.CP"
START = date(2010, 1, 1)


@dataclass(frozen=True)
class Event:
    """One vintage: issued on a day, and learned about some days later."""

    issued_on: date
    known_from: datetime
    level: float


@st.composite
def histories(draw: st.DrawFn) -> list[Event]:
    days = draw(st.lists(st.integers(0, 400), min_size=1, max_size=8, unique=True))
    events = []
    for number, day in enumerate(days):
        issued = START + timedelta(days=day)
        late = draw(st.sampled_from([0, 0, 0, 1, 45, 300]))
        known = end_of_day(issued + timedelta(days=late))
        events.append(Event(issued, known, 100.0 + number))
    return events


def slow_answer(events: list[Event], moment: datetime) -> Event | None:
    """The definition, written as plainly as possible."""
    known = [e for e in events if e.known_from <= moment]
    return max(known, key=lambda e: e.issued_on) if known else None


def _store(events: list[Event], catalogue: Catalogue, licences: LicenceBook) -> Store:
    spec = catalogue.series_spec(SERIES)
    periods = pd.period_range("2005-01", "2009-11", freq="M")
    vintages = []
    for event in events:
        values = pd.Series(event.level, index=periods)
        vintage = make_vintage(spec, event.issued_on, values, event.known_from)
        vintages.append(replace(vintage, vintage_id=f"d:{event.issued_on}"))
    store = Store(":memory:", licences)
    store.append([artifact()], catalogue.series, vintages, [])
    return store


@settings(max_examples=1_000, deadline=None)
@given(events=histories(), days=st.lists(st.integers(-5, 800), min_size=1, max_size=6))
def test_as_of_matches_the_definition(
    events: list[Event], days: list[int], catalogue: Catalogue, licences: LicenceBook
) -> None:
    made_up = synthetic_catalogue(catalogue)
    with _store(events, made_up, licences) as store:
        for day in days:
            when = START + timedelta(days=day)
            expected = slow_answer(events, cutoff(when))
            known = information_set(store, made_up, licences, when)
            if expected is None:
                assert TARGET not in known.targets
                continue
            view = known.series(TARGET)
            assert view.vintage.issued_on == expected.issued_on
            assert view.vintage.known_from <= cutoff(when)
            # Every figure is from that one vintage. None comes from another.
            assert set(view.values) == {expected.level}


@settings(max_examples=200, deadline=None)
@given(events=histories(), day=st.integers(0, 800))
def test_learning_something_later_never_changes_the_past(
    events: list[Event], day: int, catalogue: Catalogue, licences: LicenceBook
) -> None:
    made_up = synthetic_catalogue(catalogue)
    when = START + timedelta(days=day)
    earlier = [e for e in events if e.known_from <= cutoff(when)]
    if not earlier:
        return
    with (
        _store(events, made_up, licences) as everything,
        _store(earlier, made_up, licences) as only_then,
    ):
        now = information_set(everything, made_up, licences, when).series(TARGET)
        then = information_set(only_then, made_up, licences, when).series(TARGET)
    assert now.vintage.vintage_id == then.vintage.vintage_id
    pd.testing.assert_series_equal(now.values, then.values)


def test_the_boundary_is_the_last_instant_of_the_day() -> None:
    last = cutoff(date(2005, 3, 31))
    assert last + timedelta(microseconds=1) == datetime(2005, 4, 1, tzinfo=UTC)
