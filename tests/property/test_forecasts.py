"""Properties that must hold for any history, not only for chosen examples."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from macrotelos.core.periods import Measure
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.licence import LicenceBook
from macrotelos.data.synthetic import synthetic_catalogue
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.estimated import (
    ESTIMATED,
    Airline,
    Autoregression,
    DampedTrend,
    Estimated,
)
from macrotelos.forecasting.sample import Sample
from validation.histories import (
    CHANGES,
    History,
    Shape,
    draw_history,
    made_and_changed,
)
from validation.series import published

LONGER: dict[Measure, Shape] = {
    "level": Shape("Q.B1GQ_Q", "Q", "1988Q1", 2),
    "index": Shape("M.CP", "M", "1999-01", 2),
    "rate": Shape("M.UNEMP", "M", "2000-01", 1),
}


def histories() -> st.SearchStrategy[History]:
    seeds = st.tuples(st.integers(0, 2**32 - 1))
    months = st.lists(st.integers(1, 30), min_size=1, max_size=3, unique=True).map(tuple)
    return st.builds(History, seeds, st.integers(0, 2), months, st.sampled_from(CHANGES))


# Four batches of 250 can run side by side. The batch number keeps their histories apart.
@pytest.mark.parametrize("batch", [1, 2, 3, 4])
@settings(max_examples=250, deadline=None)
@given(history=histories())
def test_later_editions_never_change_a_benchmark(
    batch: int, history: History, catalogue: Catalogue, licences: LicenceBook
) -> None:
    history = History((batch, *history.seed), history.before, history.after, history.change)
    made, changed = made_and_changed(
        history, synthetic_catalogue(catalogue), licences, BENCHMARKS, LONGER
    )
    assert made == 3 * 4 + 2 * 5 + 1 * 5  # every benchmark for one country
    assert changed == 0


@pytest.mark.parametrize("batch", range(20))
def test_later_editions_never_change_a_model_that_estimates(
    batch: int, catalogue: Catalogue, licences: LicenceBook
) -> None:
    """100 histories, 5 in each batch. The full validation run has 1,000 others."""
    made_up = synthetic_catalogue(catalogue)
    for i in range(5):
        history = draw_history(505, batch, i)
        made, changed = made_and_changed(history, made_up, licences, ESTIMATED)
        assert made == 2 * 4 + 2 * 5 + 2 * 5, history
        assert changed == 0, history


# Base years are not to be trusted, so a price index in another base must give the same forecasts.


@pytest.mark.parametrize("model", [Autoregression("index"), Airline()], ids=lambda m: m.name)
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), power=st.floats(-3, 6))
def test_a_new_base_year_changes_no_forecast(model: Estimated, seed: int, power: float) -> None:
    given = published("index", 130, seed)
    rebased = Sample("index", given.first, given.figures * 10**power)
    assert last(model, rebased) == pytest.approx(last(model, given), abs=1e-8)


@pytest.mark.parametrize("model", [Autoregression("rate"), DampedTrend()], ids=lambda m: m.name)
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), shift=st.floats(-15, 40))
def test_a_higher_rate_throughout_gives_a_forecast_higher_by_the_same(
    model: Estimated, seed: int, shift: float
) -> None:
    given = published("rate", 130, seed)
    shifted = Sample("rate", given.first, given.figures + shift)
    expected = [value + shift for value in last(model, given)]
    assert last(model, shifted) == pytest.approx(expected, abs=1e-8)


def last(model: Estimated, sample: Sample) -> list[float]:
    """Return the forecasts from the newest figure."""
    values = model.forecasts(sample, [1, 3, 14], since=len(sample) - 1).values
    return [float(value) for value in values[:, -1]]
