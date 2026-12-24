"""How often intervals hold the truth, on artificial data from each model's own process."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from macrotelos.core.periods import Measure
from macrotelos.econometrics.search import Floats
from macrotelos.forecasting.estimated import ESTIMATED, Airline, Arma, DampedTrend
from macrotelos.forecasting.models import Model, first_error_position, predict
from macrotelos.forecasting.sample import Sample, in_target_units
from validation.fast import Fast
from validation.series import SETTINGS, WARM_UP, airline, arma, damped, fixed_season

LEVELS = (80, 95)
# The two settings of acceptance criterion 3: an AR(2), quarterly and monthly.
OWN_LAGS: dict[Measure, tuple[float, float]] = {
    "level": (0.5, 0.3),
    "index": (0.4, 0.2),
    "rate": (0.4, 0.2),
}


@dataclass(frozen=True)
class Case:
    """One model on one target, with the number of figures and of steps ahead."""

    model: str
    measure: Measure
    length: int
    steps: int


@dataclass(frozen=True)
class Draw:
    """The setting used, and the levels whose interval held the truth."""

    setting: tuple[float, ...]
    held: tuple[int, ...]


def economy(case: Case, seed: int, draw: int) -> tuple[tuple[float, ...], Sample]:
    """Make figures from the model's own process, running on beyond the forecast date.

    The settings take turns. Shocks are normal, because the interval's shape is not what is tested.
    """
    random = np.random.default_rng([seed, case.length, case.steps, draw])
    shocks = random.standard_normal(case.length + case.steps + WARM_UP)
    if case.model == "ar_bic":
        setting: tuple[float, ...] = OWN_LAGS[case.measure]
        x = autoregression(shocks, OWN_LAGS[case.measure])
        if case.measure == "rate":
            return setting, _monthly("rate", 20 + 0.1 * x)
        size, mean = (0.6, 0.5) if case.measure == "level" else (0.3, 0.2)
        prices = np.exp((460 + np.cumsum(mean + size * x)) / 100)
        if case.measure == "index":
            return setting, _monthly("index", prices)
        return setting, Sample("level", pd.Period("1900Q1", "Q"), prices)
    if case.model == "arma_11":
        setting = _turn(SETTINGS["arma"], draw)
        growth = np.cumsum(arma(shocks, setting))
        return setting, Sample("level", pd.Period("1900Q1", "Q"), np.exp((460 + growth) / 100))
    if case.model == "airline":
        setting = _turn(SETTINGS["airline"], draw)
        logs = airline(shocks, setting) if setting else fixed_season(shocks)
        return setting, _monthly("index", np.exp(logs / 100))
    setting = _turn(SETTINGS["damped"], draw)
    return setting, _monthly("rate", damped(shocks, setting))


def _turn(settings: tuple[tuple[float, ...], ...], draw: int) -> tuple[float, ...]:
    return settings[draw % len(settings)]


def _monthly(measure: Measure, figures: Floats) -> Sample:
    return Sample(measure, pd.Period("1900-01", "M"), figures)


def autoregression(shocks: Floats, lags: tuple[float, float]) -> Floats:
    """Make an AR(2) around zero, and leave out the warm-up."""
    x = np.zeros(len(shocks))
    for t in range(2, len(x)):
        x[t] = lags[0] * x[t - 1] + lags[1] * x[t - 2] + shocks[t]
    return x[WARM_UP:]


def one_draw(case: Case, seed: int, draw: int, *, fast: bool = False) -> Draw:
    """Forecast one artificial economy, then look at what happened.

    `fast` estimates every past date in one sweep. See validation/fast.py.
    """
    setting, known, truth = _economy(case, seed, draw)
    made = predict(_model(case, fast=fast), known, case.steps)
    bounds = {level: made.distribution.interval(level) for level in LEVELS}
    held = tuple(level for level, (low, high) in bounds.items() if low <= truth <= high)
    return Draw(setting, held)


@dataclass(frozen=True)
class Ways:
    """The largest differences between the package and one sweep, on one series.

    `interval` is the largest difference in either end of the 80% or 95% interval, as a share of
    the interval's width.
    """

    past_forecast: float
    interval: float
    same_held: bool


def compare_ways(case: Case, seed: int, draw: int) -> Ways:
    """Forecast one series both ways: with the package itself, and in one sweep."""
    _, known, truth = _economy(case, seed, draw)
    since = first_error_position(case.measure)
    pasts, bounds = [], []
    for fast in (False, True):
        model = _model(case, fast=fast)
        pasts.append(model.forecasts(known, [case.steps], since).values[:, since:])
        made = predict(model, known, case.steps).distribution
        bounds.append(np.array([made.interval(level) for level in LEVELS]))
    widths = np.diff(bounds[0], axis=1)
    held = [(b[:, 0] <= truth) & (truth <= b[:, 1]) for b in bounds]
    return Ways(
        past_forecast=float(np.abs(pasts[0] - pasts[1]).max()),
        interval=float((np.abs(bounds[0] - bounds[1]) / widths).max()),
        same_held=bool((held[0] == held[1]).all()),
    )


def _model(case: Case, *, fast: bool) -> Model:
    model = next(m for m in ESTIMATED[case.measure] if m.name == case.model)
    if fast and isinstance(model, Airline | Arma | DampedTrend):
        return Fast(model)
    return model


def _economy(case: Case, seed: int, draw: int) -> tuple[tuple[float, ...], Sample, float]:
    setting, whole = economy(case, seed, draw)
    known = Sample(whole.measure, whole.first, whole.figures[: case.length])
    return setting, known, float(in_target_units(whole)[-1])


def inside(case: Case, seed: int, draw: int) -> tuple[int, ...]:
    """Return the levels whose interval held the truth."""
    return one_draw(case, seed, draw).held
