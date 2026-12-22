"""The models that estimate something: what they may see, when they refit, and what they record."""

import itertools
from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Measure
from macrotelos.data.pipeline import Workspace
from macrotelos.econometrics.airline import AirlineFits
from macrotelos.econometrics.arma import ArmaFits
from macrotelos.econometrics.autoregression import AutoregressionFits
from macrotelos.econometrics.damped_trend import DampedTrendFits
from macrotelos.econometrics.estimation import Fits
from macrotelos.forecasting.engine import kind_of_target
from macrotelos.forecasting.estimated import (
    ESTIMATED,
    Airline,
    Arma,
    Autoregression,
    DampedTrend,
    Estimated,
)
from macrotelos.forecasting.models import (
    Prediction,
    first_error_position,
    predict,
    predict_each,
)
from macrotelos.forecasting.origins import HORIZONS
from macrotelos.forecasting.sample import UNITS, Floats, Sample, bridged
from validation.series import published

STEPS = [1, 3, 12, 14]
Build = Callable[[int], Estimated]
BUILDS: list[Build] = [
    lambda r: Autoregression("level", r),
    lambda r: Arma(refit_every=r),
    lambda r: Autoregression("index", r),
    lambda r: Airline(refit_every=r),
    lambda r: Autoregression("rate", r),
    lambda r: DampedTrend(refit_every=r),
]
IDS = [f"{build(1).name}-{build(1).measure}" for build in BUILDS]
LENGTHS: dict[Measure, int] = {"level": 95, "index": 118, "rate": 106}
every_model = pytest.mark.parametrize("build", BUILDS, ids=IDS)


def make_sample(measure: Measure, length: int = 0) -> Sample:
    return published(measure, length or LENGTHS[measure], seed=1)


def history(model: Estimated, sample: Sample) -> Floats:
    return model.forecasts(sample, STEPS, since=first_error_position(model.measure)).values


# What each past position may see


@every_model
@pytest.mark.parametrize("every", [1, 3, 12])
def test_no_position_sees_a_later_figure(build: Build, every: int) -> None:
    """Change every figure after a position. It, and all before it, must stay the same exactly."""
    model = build(every)
    sample = make_sample(model.measure)
    whole = history(model, sample)
    since, last = first_error_position(model.measure), len(sample) - 1
    assert np.isnan(whole[:, :since]).all()
    assert np.isfinite(whole[:, since:]).all()
    for position in (since, (since + last) // 2, last - 1):
        figures = np.array(sample.figures)
        shocks = np.random.default_rng(position).normal(0, 0.02, last - position)
        figures[position + 1 :] *= np.exp(np.cumsum(shocks))
        altered = history(model, Sample(sample.measure, sample.first, figures))
        assert altered[:, : position + 1].tobytes() == whole[:, : position + 1].tobytes()
        assert altered[:, -1].tobytes() != whole[:, -1].tobytes()


@every_model
@pytest.mark.parametrize("every", [1, 3, 12])
def test_every_past_forecast_equals_the_one_from_an_edition_cut_there(
    build: Build, every: int
) -> None:
    """Cut the edition at each fitting date in turn. What was in force until then must be the same.

    With a fit every period, that is the forecast from the cut edition itself. Otherwise it also
    covers the dates in between, which bring older parameters up to date.
    """
    model = build(every)
    sample = make_sample(model.measure)
    whole = history(model, sample)
    since, last = first_error_position(model.measure), len(sample) - 1
    compared = 0
    for cut in range(last - every, since - 1, -every):
        edition = Sample(sample.measure, sample.first, sample.figures[: cut + 1])
        begin = max(cut - every + 1, since)
        there = model.forecasts(edition, STEPS, since=begin).values
        assert there[:, begin:].tobytes() == whole[:, begin : cut + 1].tobytes()
        compared += cut + 1 - begin
    assert compared == last - every + 1 - since


@every_model
def test_the_schedule_never_changes_the_forecast_itself(build: Build) -> None:
    sample = make_sample(build(1).measure)
    monthly, quarterly, yearly = (history(build(every), sample) for every in (1, 3, 12))
    assert monthly[:, -1].tobytes() == quarterly[:, -1].tobytes() == yearly[:, -1].tobytes()
    assert not np.array_equal(monthly, quarterly, equal_nan=True)


# The same forecasts again: one plain fit for each date, and changes worked out one at a time


def plain(
    model: Estimated, figures: Floats, steps: list[int], fitted_on: int | None = None
) -> list[float]:
    """Forecast from the last figure, by the definition of each target.

    The parameters may come from the first `fitted_on` figures only.
    """
    logs = [100 * float(np.log(f)) for f in figures]
    changes = np.array([b - a for a, b in itertools.pairwise(logs)])
    fits: Fits
    if model.measure == "level":
        fits = ArmaFits(changes) if isinstance(model, Arma) else AutoregressionFits(changes, 4)
    elif model.measure == "rate":
        smooth = isinstance(model, DampedTrend)
        fits = DampedTrendFits(figures) if smooth else AutoregressionFits(figures, 13)
    elif isinstance(model, Airline):
        fits = AirlineFits(np.array(logs))
    else:
        fits = AutoregressionFits(changes, 13)
    lost = lost_at_the_start(model)
    found = fits.fit((fitted_on or len(figures)) - 1 - lost)
    end = np.array([len(figures) - 1 - lost])
    path = fits.forecasts(found.parameters[None], end, max(steps))[0].tolist()
    if model.measure != "index":
        return [float(path[step - 1]) for step in steps]
    if isinstance(model, Airline):
        whole = [*logs, *path]
        return [float(whole[len(logs) + step - 1] - whole[len(logs) + step - 13]) for step in steps]
    monthly = [*changes.tolist(), *path]
    return [float(sum(monthly[: len(changes) + step][-12:])) for step in steps]


def lost_at_the_start(model: Estimated) -> int:
    """Return 1 for the models of changes, which have one figure fewer."""
    return int(model.measure == "level" or (model.measure == "index" and model.method == "ar_bic"))


@every_model
def test_past_errors_equal_a_plain_fit_at_every_date(build: Build) -> None:
    model = build(1)
    sample = make_sample(model.measure)
    whole = history(model, sample)
    for position in range(first_error_position(model.measure), len(sample)):
        expected = plain(model, sample.figures[: position + 1], STEPS)
        assert whole[:, position] == pytest.approx(expected, abs=1e-9)


# Known answers


def centres(model: Estimated, sample: Sample, steps: list[int]) -> list[float]:
    """Return the forecasts from the last figure alone, without the past errors."""
    values = model.forecasts(sample, steps, since=len(sample) - 1).values
    return [float(value) for value in values[:, -1]]


@pytest.mark.parametrize("model", [Autoregression("index"), Airline()], ids=lambda m: m.name)
def test_a_steady_pattern_gives_its_own_twelve_month_change(model: Estimated) -> None:
    """Prices rise by 0.2 a month plus a pattern, so 2.4 a year. Each month's change is unlike the
    next, so taking 11 or 13 months would give another answer.
    """
    months = np.arange(160)
    pattern = np.array([1.5, -0.7, 0.4, 0.9, -1.1, 0.2, -0.3, 0.8, -1.6, 0.5, 0.1, -0.7])
    noise = 1e-3 * np.random.default_rng(5).normal(0, 1, 160)
    logs = 460 + np.cumsum(0.2 + pattern[months % 12]) + noise
    sample = Sample("index", pd.Period("1990-04", "M"), np.exp(logs / 100))
    assert centres(model, sample, [1, 5, 11, 12, 13, 17]) == pytest.approx([2.4] * 6, abs=0.02)


def test_growth_and_rates_are_forecast_in_their_own_units() -> None:
    """Growth of 0.7 a quarter in 100 x log units, and a rate that stays near 6 percent."""
    noise = np.random.default_rng(6).normal(0, 1, 200)
    output = Sample("level", pd.Period("1970Q1", "Q"), np.exp(np.cumsum(0.007 + noise / 1e4)))
    for growth in (Autoregression("level"), Arma()):
        assert centres(growth, output, [1, 4]) == pytest.approx([0.7, 0.7], abs=0.02)
    steady = Sample("rate", pd.Period("1990-04", "M"), 6 + noise / 100)
    for rate in (Autoregression("rate"), DampedTrend()):
        assert centres(rate, steady, [1, 3]) == pytest.approx([6, 6], abs=0.02)


@pytest.mark.parametrize("model", [Autoregression("index"), Airline()], ids=lambda m: m.name)
@pytest.mark.parametrize("factor", [0.013, 7.0, 1e4])
def test_the_base_year_of_a_price_index_does_not_matter(model: Estimated, factor: float) -> None:
    sample = make_sample("index")
    rebased = Sample("index", sample.first, sample.figures * factor)
    assert history(model, rebased) == pytest.approx(history(model, sample), abs=1e-8, nan_ok=True)


# What is stated, refused and recorded


def test_each_model_states_its_target_frequency_unit_and_horizons(full_demo: Workspace) -> None:
    for target in full_demo.catalogue.targets:
        frequency, measure = kind_of_target(full_demo.catalogue, target)
        for model in ESTIMATED[measure]:
            assert isinstance(model, Estimated)
            assert model.measure == measure
            assert model.frequency == frequency
            assert model.unit == UNITS[measure]
            assert model.horizons == HORIZONS[frequency]
            assert model.refit_every == 1
    names = {measure: [m.name for m in models] for measure, models in ESTIMATED.items()}
    assert names == {
        "level": ["ar_bic", "arma_11"],
        "index": ["ar_bic", "airline"],
        "rate": ["ar_bic", "damped_trend"],
    }
    assert Airline(refit_every=12).name == "airline_every_12"
    assert Airline(refit_every=12).settings["refit_every"] == 12


def test_a_model_refuses_what_it_was_not_made_for() -> None:
    with pytest.raises(ValueError, match="airline is set up for index, not rate"):
        Airline().forecasts(make_sample("rate"), [1])
    with pytest.raises(ValueError, match="every period"):
        Airline(refit_every=0)
    with pytest.raises(CannotForecastError, match="50 figures are too few"):
        predict(Airline(), make_sample("index", 50), 1)


@every_model
def test_a_constant_series_is_refused_with_a_reason(build: Build) -> None:
    model = build(1)
    first = pd.Period("1970Q1", "Q") if model.measure == "level" else pd.Period("1990-04", "M")
    flat = Sample(model.measure, first, np.full(120, 5.0))
    with pytest.raises(CannotForecastError, match="never change"):
        predict(model, flat, 1)


@every_model
def test_an_uncollected_month_ends_the_past_errors_but_not_the_forecast(build: Build) -> None:
    """Past forecasts after the gap would need the missing figure. The real one bridges it."""
    model = build(1)
    sample = make_sample(model.measure, LENGTHS[model.measure] + 20)
    figures = np.array(sample.figures)
    figures[-6] = np.nan
    gapped = Sample(sample.measure, sample.first, figures)
    before = Sample(sample.measure, sample.first, figures[:-6])
    # A forecast 3 ahead can reach over the gap. Growth just after it needs the missing figure.
    beyond = {1: 0, 3: 1 if model.measure == "level" else 2}
    for step, prediction in predict_each(model, gapped, [1, 3]).items():
        assert isinstance(prediction, Prediction)
        assert prediction.bridged
        assert prediction.distribution.centre == centres(model, bridged(gapped), [step])[0]
        assert prediction.notes is not None
        assert prediction.notes.own.parameters
        whole = predict(model, before, step)
        assert prediction.errors_used == whole.errors_used + beyond[step]
        if step == 1:
            assert prediction.distribution.scale == whole.distribution.scale
