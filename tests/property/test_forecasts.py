"""Whatever is published after a date, the forecasts made on that date stay the same."""

from dataclasses import dataclass, replace
from datetime import date

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from macrotelos.core.periods import Measure, month_end
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.information import information_set
from macrotelos.data.licence import LicenceBook
from macrotelos.data.records import Vintage
from macrotelos.data.store import Store
from macrotelos.data.synthetic import synthetic_catalogue
from macrotelos.forecasting.engine import make_forecasts
from macrotelos.forecasting.records import Forecast
from tests.conftest import NOW, artifact, make_vintage

ORIGIN = pd.Period("2010-06", "M")
# Series, first period, and how many months its newest figure trails its edition.
SHAPES: dict[Measure, tuple[str, str, int]] = {
    "level": ("Q.B1GQ_Q", "1988Q1", 2),
    "index": ("M.CP", "1999-01", 2),
    "rate": ("M.UNEMP", "2000-01", 1),
}


def edition(catalogue: Catalogue, measure: Measure, month: pd.Period, seed: list[int]) -> Vintage:
    """One edition. Its history is shared with the others, plus revisions of its own."""
    code, first, delay = SHAPES[measure]
    frequency = "Q" if measure == "level" else "M"
    last = (month - delay + 1).asfreq(frequency) - 1
    periods = pd.period_range(first, last, freq=frequency)
    shared = np.random.default_rng(seed).normal(0, 1, 400)[: len(periods)]
    revision = np.random.default_rng([*seed, month.ordinal]).normal(0, 0.2, len(periods))
    steps = shared + revision
    if measure == "rate":
        figures = 30 + np.cumsum(steps) / 10
    else:
        figures = 100 * np.exp(np.cumsum(0.003 + steps / 200))
    spec = catalogue.series_spec(f"synthetic.oecd.stes_rev.USA.{code}")
    return make_vintage(spec, month_end(month.year, month.month), pd.Series(figures, index=periods))


def forecasts(
    vintages: list[Vintage], catalogue: Catalogue, licences: LicenceBook, day: date
) -> list[Forecast]:
    with Store(":memory:", licences) as store:
        store.append([artifact()], catalogue.series, vintages, [])
        return make_forecasts(information_set(store, catalogue, licences, day), catalogue, NOW)


@dataclass(frozen=True)
class History:
    """Editions up to the forecast date, and two different versions of what came afterwards."""

    seed: int
    before: int
    after: tuple[int, ...]
    change: str


def histories() -> st.SearchStrategy[History]:
    months = st.lists(st.integers(1, 30), min_size=1, max_size=3, unique=True).map(tuple)
    change = st.sampled_from(["removed", "replaced", "multiplied"])
    return st.builds(History, st.integers(0, 2**32 - 1), st.integers(0, 2), months, change)


# Four batches of 250 can run side by side. The batch number keeps their histories apart.
@pytest.mark.parametrize("batch", [1, 2, 3, 4])
@settings(max_examples=250, deadline=None)
@given(history=histories())
def test_later_editions_never_change_a_forecast(
    batch: int, history: History, catalogue: Catalogue, licences: LicenceBook
) -> None:
    made_up = synthetic_catalogue(catalogue)
    day = month_end(ORIGIN.year, ORIGIN.month)
    known, later, altered = [], [], []
    for measure in SHAPES:
        seed = [batch, history.seed]
        known += [edition(made_up, measure, ORIGIN - i, seed) for i in range(history.before + 1)]
        real = [edition(made_up, measure, ORIGIN + i, seed) for i in history.after]
        later += real
        if history.change == "replaced":
            altered += [edition(made_up, measure, ORIGIN + i, [0, *seed]) for i in history.after]
        elif history.change == "multiplied":
            altered += [replace(v, values=v.values * 1000) for v in real]
    one = forecasts(known + later, made_up, licences, day)
    other = forecasts(known + altered, made_up, licences, day)
    made = [f for f in one if f.status == "made"]
    assert len(made) == 3 * 4 + 2 * 5 + 1 * 5  # every benchmark for one country
    # A fingerprint covers every field, with each number written out in full.
    assert [f.fingerprint for f in one] == [f.fingerprint for f in other]
