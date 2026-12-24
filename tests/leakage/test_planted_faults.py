"""Faults planted on purpose. Each must be stopped, or must show up in the numbers."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.errors import LookAheadError
from macrotelos.core.periods import cutoff, month_end
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.information import InformationSet, information_set
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import Workspace
from macrotelos.data.records import Vintage
from macrotelos.data.store import Store
from macrotelos.data.synthetic import synthetic_catalogue
from macrotelos.forecasting.benchmarks import BENCHMARKS, BaseEffect
from macrotelos.forecasting.engine import make_forecasts
from macrotelos.forecasting.models import History, Model
from macrotelos.forecasting.outcomes import OutcomeBook
from macrotelos.forecasting.records import Forecast
from macrotelos.forecasting.sample import Sample
from tests.conftest import NOW, artifact, make_vintage, smooth_index

SERIES = "synthetic.oecd.stes_rev.USA."
DAY = date(2010, 6, 30)


def known_on(
    day: date, vintages: list[Vintage], catalogue: Catalogue, licences: LicenceBook
) -> InformationSet:
    with Store(":memory:", licences) as store:
        store.append([artifact()], catalogue.series, vintages, [])
        return information_set(store, catalogue, licences, day)


def made(forecasts: list[Forecast]) -> list[Forecast]:
    return [f for f in forecasts if f.status == "made"]


def test_a_later_edition_under_an_earlier_date_is_stopped(full_demo: Workspace) -> None:
    later = full_demo.known_at(date(2010, 7, 31)).series("USA.cpi")
    mixed = InformationSet(cutoff(DAY), {"USA.cpi": later})
    with pytest.raises(LookAheadError, match="ed:201007, was not known on 2010-06-30"):
        make_forecasts(mixed, full_demo.catalogue, NOW, BENCHMARKS)


def test_an_assumed_release_date_is_not_taken_for_an_edition(full_demo: Workspace) -> None:
    guessed = full_demo.known_at(date(2006, 6, 30), allow_assumed_release=True)
    with pytest.raises(LookAheadError, match=r"GBR\.cpi was cut back using an assumed release"):
        make_forecasts(guessed, full_demo.catalogue, NOW, BENCHMARKS)


def test_an_edition_rewritten_later_does_not_reach_back(
    catalogue: Catalogue, licences: LicenceBook
) -> None:
    """The source changes its June edition in August. Forecasts from June must not notice."""
    made_up = synthetic_catalogue(catalogue)
    noisy = smooth_index("1990-01", "2010-04") * (1 + np.sin(np.arange(244)) / 500)
    june = make_vintage(made_up.series_spec(SERIES + "M.CP"), DAY, noisy)
    rewritten = replace(
        june,
        vintage_id="ed:201006, rewritten",
        known_from=cutoff(date(2010, 8, 9)),
        values=june.values * (1 + np.cos(np.arange(244)) / 50),
    )
    alone = make_forecasts(known_on(DAY, [june], made_up, licences), made_up, NOW, BENCHMARKS)
    both = make_forecasts(
        known_on(DAY, [june, rewritten], made_up, licences), made_up, NOW, BENCHMARKS
    )
    assert len(made(alone)) == 10
    assert alone == both
    september = known_on(date(2010, 9, 30), [june, rewritten], made_up, licences)
    assert september.series("USA.cpi").vintage.vintage_id == rewritten.vintage_id


def test_an_edition_with_the_wrong_date_is_stopped(
    catalogue: Catalogue, licences: LicenceBook
) -> None:
    """Dated June, but it holds a figure for July. It must really be a later edition."""
    made_up = synthetic_catalogue(catalogue)
    wrong = make_vintage(
        made_up.series_spec(SERIES + "M.CP"), DAY, smooth_index("1990-01", "2010-07")
    )
    with pytest.raises(LookAheadError, match="2010-07 had not ended by 2010-06-30"):
        make_forecasts(known_on(DAY, [wrong], made_up, licences), made_up, NOW, BENCHMARKS)


@dataclass(frozen=True)
class Straight:
    """Continues a straight line. On a straight line it is exactly right, and only there."""

    slope: float
    name: str = "straight"
    version: str = "1"

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return {}

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        return History(np.stack([sample.figures + self.slope * step for step in steps]))


def prices_that_return_to_normal(months: pd.PeriodIndex, known_to: pd.Period) -> pd.Series:
    """Random monthly changes, then from `known_to` the five-year average for each month.

    The base effect is exactly right from that month on, while 12-month rates still move a lot.
    """
    changes = np.random.default_rng(3).normal(0.002, 0.004, len(months))
    last = int(known_to.ordinal - months[0].ordinal)
    for place in range(last + 1, len(months)):
        same_month = [i for i in range(place - 12, 0, -12) if i <= last][:5]
        changes[place] = changes[same_month].mean()
    return pd.Series(np.exp(np.cumsum(changes)), index=months)


def test_forecast_and_outcome_are_about_the_same_period(
    catalogue: Catalogue, licences: LicenceBook
) -> None:
    """Two worlds where the right answer is known. Off by one month, the two sides would not meet.

    The jobless rate rises by 0.1 a month, with a trace of noise because an interval needs a width.
    Prices behave as the base effect expects.
    """
    made_up = synthetic_catalogue(catalogue)
    months = pd.period_range("2009-01", "2012-12", freq="M")
    history = pd.period_range("1985-01", "2012-12", freq="M")
    prices = prices_that_return_to_normal(history, pd.Period(DAY, "M") - 2)
    noise = 1e-9 * np.random.default_rng(1).normal(0, 1, len(history))
    jobless = pd.Series(5 + 0.1 * np.arange(len(history)) + noise, index=history)
    vintages = [
        make_vintage(
            made_up.series_spec(SERIES + code),
            month_end(month.year, month.month),
            figures[: month - 2],
        )
        for month in months
        for code, figures in (("M.UNEMP", jobless), ("M.CP", prices))
    ]
    with Store(":memory:", licences) as store:
        store.append([artifact()], made_up.series, vintages, [])
        known = {
            m: information_set(store, made_up, licences, month_end(m.year, m.month)) for m in months
        }
    models: dict[str, tuple[Model, ...]] = {
        "level": (),
        "index": (BaseEffect(),),
        "rate": (Straight(0.1),),
    }
    forecasts = made(make_forecasts(known[pd.Period(DAY, "M")], made_up, NOW, models))  # type: ignore[arg-type]
    assert len(forecasts) == 10
    books = {
        "USA.cpi": OutcomeBook("USA.cpi", "index", known),
        "USA.unemployment": OutcomeBook("USA.unemployment", "rate", known),
    }
    for forecast in forecasts:
        period = pd.Period(forecast.period, "M")
        assert period == pd.Period(DAY, "M") + forecast.horizon
        book, definition = books[forecast.target], forecast.definition_id or ""
        same, next_one = (
            book.find(p, "plus_3_months", definition, months[-1]).value
            for p in (period, period + 1)
        )
        assert forecast.centre == pytest.approx(same, abs=1e-6)
        # A year ahead, every month in the price window is an average one, so neighbours agree.
        if (forecast.target, forecast.horizon) != ("USA.cpi", 12):
            assert forecast.centre != pytest.approx(next_one, abs=0.01)


def test_growth_is_taken_once(catalogue: Catalogue, licences: LicenceBook) -> None:
    """Output that grows by about 1% a quarter must be forecast to grow by about 1%."""
    made_up = synthetic_catalogue(catalogue)
    quarters = pd.period_range("1980Q1", "2010Q1", freq="Q")
    wobble = np.sin(np.arange(len(quarters))) / 1e4
    level = pd.Series(1e6 * 1.01 ** np.arange(len(quarters)) * (1 + wobble), index=quarters)
    spec = made_up.series_spec(SERIES + "Q.B1GQ_Q")
    known = known_on(DAY, [make_vintage(spec, DAY, level)], made_up, licences)
    forecasts = made(make_forecasts(known, made_up, NOW, BENCHMARKS))
    assert len(forecasts) == 12
    for forecast in forecasts:
        assert forecast.centre == pytest.approx(100 * np.log(1.01), abs=0.03)
    growth = level.pct_change().dropna() * 100
    again = make_vintage(spec, DAY, growth - growth.mean())
    with pytest.raises(ValueError, match="Are these growth rates"):
        make_forecasts(known_on(DAY, [again], made_up, licences), made_up, NOW, BENCHMARKS)


def test_a_missing_row_is_stopped(full_demo: Workspace) -> None:
    """A lost row would move every later figure one period back."""
    known = full_demo.known_at(DAY)
    view = known.series("USA.cpi")
    values = view.values
    broken = InformationSet(
        known.as_of, {"USA.cpi": replace(view, _values=values.drop(values.index[200]))}
    )
    with pytest.raises(ValueError, match="period with no row"):
        make_forecasts(broken, full_demo.catalogue, NOW, BENCHMARKS)


def test_an_empty_edition_gives_a_reason(full_demo: Workspace) -> None:
    known = full_demo.known_at(DAY)
    view = known.series("USA.cpi")
    empty = InformationSet(known.as_of, {"USA.cpi": replace(view, _values=view.values * np.nan)})
    reasons = {
        f.reason
        for f in make_forecasts(empty, full_demo.catalogue, NOW, BENCHMARKS)
        if f.target == "USA.cpi"
    }
    assert reasons == {"the edition holds no figures"}
