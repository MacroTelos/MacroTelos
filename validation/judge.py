"""Judge one fit against the reference. See docs/ECONOMIC_METHODOLOGY.md for the rules."""

import warnings
from dataclasses import dataclass, field

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from macrotelos.econometrics.airline import AirlineFits, AirlineProblem, twice_differenced
from macrotelos.econometrics.arma import ArmaFits, ArmaProblem
from macrotelos.econometrics.damped_trend import DampedTrendFits, DampedTrendProblem
from macrotelos.econometrics.estimation import Estimate, Fitted, NotConvergedError, Problem
from macrotelos.econometrics.search import Floats
from validation.reference import (
    AirlineReference,
    ArmaReference,
    DampedReference,
    Reference,
    search,
)
from validation.series import Kind, Recipe

MOST_SHORT = 1e-6  # log-likelihood below the reference
MOST_FORMULA_GAP = 1e-6  # log-likelihood, library against reference at the same parameters
MOST_PARAMETER_GAP = 1e-4
MOST_FORECAST_GAP = 1e-3  # in standard deviations of the errors
STEPS = {"airline": 17, "arma": 6, "damped": 17}  # the furthest any real forecast looks

FITS: dict[Kind, type[AirlineFits | ArmaFits | DampedTrendFits]] = {
    "airline": AirlineFits,
    "arma": ArmaFits,
    "damped": DampedTrendFits,
}
REFERENCES: dict[Kind, type[AirlineReference | ArmaReference | DampedReference]] = {
    "airline": AirlineReference,
    "arma": ArmaReference,
    "damped": DampedReference,
}


def problem_for(kind: Kind, x: Floats) -> Problem:
    """Return the package's problem for the whole series."""
    if kind == "airline":
        return AirlineProblem(twice_differenced(x))
    return ArmaProblem(x) if kind == "arma" else DampedTrendProblem(x)


@dataclass(frozen=True)
class Verdict:
    """How one fit compares with the reference. `faults` names every requirement it breaks."""

    recipe: Recipe
    converged: bool
    estimate: Estimate | None = None
    short: float = 0.0
    formula_gap: float = 0.0
    parameter_gap: float = 0.0
    forecast_gap: float = 0.0
    reference_short: bool = False
    faults: tuple[str, ...] = field(default=())


def library_likelihood(kind: Kind, x: Floats, parameters: Floats) -> float:
    """Ask the library itself for the log-likelihood at the given parameters."""
    if kind == "airline":
        return AirlineProblem(twice_differenced(x)).log_likelihood(parameters)
    if kind == "arma":
        return ArmaProblem(x).log_likelihood(parameters)
    level, trend = DampedReference(x).start(parameters)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(
            x,
            trend="add",
            damped_trend=True,
            initialization_method="known",
            initial_level=level,
            initial_trend=trend,
        ).fit(
            smoothing_level=parameters[0],
            smoothing_trend=parameters[0] * parameters[1],
            damping_trend=parameters[2],
            optimized=False,
        )
    mean_square = float(np.mean((x - fit.fittedvalues) ** 2))
    return float(-0.5 * len(x) * (np.log(2 * np.pi * mean_square) + 1))


def forecasts(kind: Kind, x: Floats, parameters: Floats, steps: int) -> Floats:
    """Return the package's forecasts in target units."""
    path = FITS[kind](x).forecasts(parameters[None], np.array([len(x) - 1]), steps)[0]
    if kind != "airline":
        return np.asarray(path)
    whole = np.append(x, path)
    return np.asarray(whole[len(x) :] - whole[len(x) - 12 : -12])


def judge(recipe: Recipe) -> Verdict:
    """Make the series, fit it with the package, and compare that with the reference."""
    x = recipe.make()
    try:
        found = FITS[recipe.kind](x).fit(len(x) - 1)
    except NotConvergedError:
        return Verdict(recipe, converged=False)
    return compare(recipe, x, found)


def compare(recipe: Recipe, x: Floats, fitted: Fitted) -> Verdict:
    """Apply the four requirements to one estimate."""
    kind, found = recipe.kind, fitted.search
    assert found is not None  # noqa: S101 - every model judged here is found by a search
    model: Reference = REFERENCES[kind](x)
    best = search(model, found.parameters)
    steps = STEPS[kind]
    model.log_likelihood(best.parameters)
    size = model.spread
    short = best.log_likelihood - found.log_likelihood
    formula = abs(
        model.log_likelihood(found.parameters) - library_likelihood(kind, x, found.parameters)
    )
    theirs = best.parameters
    if isinstance(model, ArmaReference):
        theirs = np.append(theirs, model.best_mean(theirs) / model.unit)
    parameter = float(np.abs(found.parameters - theirs).max())
    expected = model.forecasts(best.parameters, steps)
    gap = np.abs(forecasts(kind, x, fitted.parameters, steps) - expected)
    forecast = float(gap.max() / size)
    tests = {
        "short": short <= MOST_SHORT,
        "formula": formula <= MOST_FORMULA_GAP,
        "parameters": found.weakly_identified or parameter <= MOST_PARAMETER_GAP,
        "forecasts": forecast <= MOST_FORECAST_GAP,
    }
    return Verdict(
        recipe,
        converged=True,
        estimate=found,
        short=short,
        formula_gap=formula,
        parameter_gap=parameter,
        forecast_gap=forecast,
        reference_short=best.short,
        faults=tuple(name for name, passed in tests.items() if not passed),
    )
