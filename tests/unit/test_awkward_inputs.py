"""Awkward figures: flat runs, a jump like 2020, near-limits, constant and very short samples."""

import numpy as np
import pytest

from macrotelos.core.errors import CannotForecastError
from macrotelos.econometrics.search import Floats
from macrotelos.forecasting.models import FEWEST_ERRORS, first_error_position, predict
from macrotelos.forecasting.sample import Sample
from tests.unit.test_estimated import Build, every_model, make_sample
from validation.judge import FITS, compare
from validation.series import Kind, Recipe

FLAT_MONTHS = 40


def awkward(kind: Kind, shape: str, length: int) -> tuple[Recipe, Floats]:
    """Make one awkward series in the units that the model is fitted in."""
    usual: dict[Kind, tuple[float, ...]] = {
        "airline": (-0.4, -0.6),
        "arma": (0.5, 0.2),
        "damped": (0.9, 0.3, 0.9),
    }
    near: dict[Kind, tuple[float, ...]] = {
        "airline": (-0.98, -0.98),
        "arma": (0.985, 0.1),
        "damped": (0.99, 0.98, 0.979),
    }
    recipe = Recipe(kind, near[kind] if shape == "limit" else usual[kind], "normal", length, (64,))
    x = np.array(recipe.make())
    middle = length // 2
    if shape == "flat":
        x[middle : middle + FLAT_MONTHS] = x[middle]
    if shape == "jump":  # in the error's units, far beyond anything the settings would make
        size = {"airline": -5.0, "arma": -20.0, "damped": 10.0}[kind]
        x[middle] += size
        x[middle + 1] -= 0.8 * size if kind == "arma" else 0.0
        if kind != "arma":
            x[middle + 1 :] += size * 0.9 ** np.arange(1, length - middle)
    return recipe, x


@pytest.mark.parametrize("length", [110, 260])
@pytest.mark.parametrize("shape", ["flat", "jump", "limit"])
@pytest.mark.parametrize("kind", ["airline", "arma", "damped"])
def test_awkward_series_still_get_the_best_estimate(kind: Kind, shape: str, length: int) -> None:
    recipe, x = awkward(kind, shape, length)
    verdict = compare(recipe, x, FITS[kind](x).fit(length - 1))
    assert verdict.faults == ()


@every_model
def test_the_shortest_sample_has_forty_past_errors(build: Build) -> None:
    """One figure fewer is refused, with the count in the reason."""
    model = build(1)
    shortest = first_error_position(model.measure) + 1 + FEWEST_ERRORS
    sample = make_sample(model.measure, shortest)
    assert predict(model, sample, 1).errors_used == FEWEST_ERRORS
    shorter = Sample(sample.measure, sample.first, sample.figures[:-1])
    with pytest.raises(CannotForecastError, match="only 39 past errors"):
        predict(model, shorter, 1)


@every_model
def test_figures_that_never_change_are_refused_with_a_reason(build: Build) -> None:
    model = build(1)
    usual = make_sample(model.measure)
    flat = Sample(usual.measure, usual.first, np.full(len(usual), 5.0))
    with pytest.raises(CannotForecastError, match="never change"):
        predict(model, flat, 1)


@every_model
def test_a_flat_start_is_recorded_as_having_no_fit(build: Build) -> None:
    """Dates with nothing to estimate from, and no earlier fit, are listed and left out.

    The date of the first change may be listed too. The damped trend cannot be settled when only the
    newest figure has moved, because its settings then make no difference to the fit.
    """
    model = build(1)
    start = first_error_position(model.measure)
    sample = make_sample(model.measure, start + 70)
    figures = np.array(sample.figures)
    figures[: start + 4] = figures[start + 4]  # the first change is at position start + 5
    made = predict(model, Sample(sample.measure, sample.first, figures), 1)
    assert made.notes is not None
    dates = tuple(str(sample.first + p) for p in range(start, start + 5))
    listed = made.notes.unfitted
    assert listed[:5] == dates
    assert len(listed) <= 6
    assert made.notes.refits_failed == listed
    assert made.notes.carried == ()
    assert made.errors_used == 70 - 1 - len(listed)


@every_model
def test_a_jump_at_the_very_end_still_gives_a_finite_forecast(build: Build) -> None:
    model = build(1)
    sample = make_sample(model.measure)
    figures = np.array(sample.figures)
    figures[-1] *= {"level": 0.8, "index": 1.05, "rate": 1.5}[model.measure]
    made = predict(model, Sample(sample.measure, sample.first, figures), 1)
    low, high = made.distribution.interval(95)
    assert np.isfinite([low, high]).all()
    assert low < high
