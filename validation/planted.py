"""Plant fits that are wrong but give no warning, and see whether the check notices.

The kinds were fixed before the models were built: stopping the library after one or three steps,
searching the variance too in log units, stopping on a lower hill, and moving the best estimate
until the log-likelihood is short by a set amount.
"""

import warnings
from dataclasses import dataclass

import numpy as np
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

from macrotelos.econometrics.airline import twice_differenced
from macrotelos.econometrics.damped_trend import DAMPING
from macrotelos.econometrics.estimation import Problem, Surface, check, estimate
from macrotelos.econometrics.search import Box, Floats, climb
from validation.judge import FITS, problem_for
from validation.series import Kind, Recipe

SHORT_BY = (1e-6, 1e-5, 1e-3)
MOST_HILLS = 6


@dataclass(frozen=True)
class Trial:
    """One estimate, how much log-likelihood it misses, and what the check and procedure made of it.

    `caught_by` names the parts of the check that failed. `short_after` is what was still missing
    after the whole procedure had started from this estimate in place of the library's.
    """

    recipe: Recipe
    kind: str
    short: float
    caught_by: tuple[str, ...]
    short_after: float


@dataclass(frozen=True)
class _Told:
    """A problem whose library gives a planted answer."""

    problem: Problem
    answer: Floats

    @property
    def box(self) -> Box:
        return self.problem.box

    def log_likelihood(self, x: Floats) -> float:
        return self.problem.log_likelihood(x)

    def library_answer(self) -> Floats:
        return self.answer


def _stopped_early(kind: Kind, x: Floats, steps: int) -> Floats:
    """Return the library's answer after a few steps of its own search."""
    if kind == "airline":
        w = twice_differenced(x)
        model = SARIMAX(w, order=(0, 0, 1), seasonal_order=(0, 0, 1, 12), concentrate_scale=True)
        return np.array(model.fit(disp=False, maxiter=steps).params)
    if kind == "arma":
        arma = ARIMA(x, order=(1, 0, 1), concentrate_scale=True)
        mean, phi, theta = arma.fit(method_kwargs={"maxiter": steps}).params
        return np.array([phi, theta, mean / float(x.std())])
    smooth = ExponentialSmoothing(
        x,
        trend="add",
        damped_trend=True,
        initialization_method="estimated",
        bounds={"damping_trend": DAMPING},
    )
    options = {"options": {"maxiter": steps}}
    found = smooth.fit(minimize_kwargs=options, use_brute=False).params
    share = found["smoothing_trend"] / found["smoothing_level"]
    return np.array([found["smoothing_level"], share, found["damping_trend"]])


def _in_log_units(x: Floats) -> Floats:
    model = SARIMAX(x / 100, order=(0, 1, 1), seasonal_order=(0, 1, 1, 12))
    return np.array(model.fit(disp=False, maxiter=500).params[:2])


def _moved(problem: Problem, best: Floats, short: float, seed: int) -> Floats:
    """Move away from the best estimate in a random direction until `short` has been lost."""
    direction = np.random.default_rng([seed, len(best)]).standard_normal(len(best))
    top = problem.log_likelihood(best)

    def place(distance: float) -> Floats:
        return problem.box.clip(best + distance * direction)

    near, far = 0.0, 0.5
    for _ in range(45):
        middle = (near + far) / 2
        if top - problem.log_likelihood(place(middle)) < short:
            near = middle
        else:
            far = middle
    return place(far)


def plant(recipe: Recipe) -> list[Trial]:
    """Fit one series. Then give its estimate, and every wrong one, to the check and procedure."""
    kind, x = recipe.kind, recipe.make()
    history = FITS[kind](x)
    problem, surface = problem_for(kind, x), history.surface(len(x) - 1)
    best = estimate(problem, surface)
    wrong: list[tuple[str, Floats]] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wrong += [(f"stopped after {n}", _stopped_early(kind, x, n)) for n in (1, 3)]
        if kind == "airline":
            wrong.append(("log units, variance searched", _in_log_units(x)))
    wrong += [("lower hill", top) for top in _lower_hills(problem, surface, best.log_likelihood)]
    for i, short in enumerate(SHORT_BY):
        where = _moved(problem, best.parameters, short, seed=recipe.seed[-1] * 10 + i)
        wrong.append((f"moved, short by {short:g}", where))
    # A correct estimate was refused if the procedure's own check sent it to the retry.
    refused = ("refused",) if best.retried else ()
    trials = [Trial(recipe, "nothing planted", 0.0, refused, 0.0)]
    for name, answer in wrong:
        point = problem.box.clip(answer)
        failed = check(problem, surface, point, _beside(surface, point))
        lost = best.log_likelihood - problem.log_likelihood(point)
        after = estimate(_Told(problem, point), surface)
        still = best.log_likelihood - after.log_likelihood
        trials.append(Trial(recipe, name, lost, tuple(failed), still))
    return trials


def _beside(surface: Surface, x: Floats) -> set[int]:
    """Return the grid points around `x`: the corners of its own cell, and one more on every side.

    The check is told that these were climbed, and nothing else. If it were told of none, it would
    refuse every estimate, and catching the planted ones would show nothing.
    """
    near = np.full(len(surface.values), fill_value=True)
    for k, (axis, value) in enumerate(zip(surface.grid.axes, x, strict=False)):
        right = min(int(np.searchsorted(axis, value)), len(axis) - 1)
        left = right if axis[right] == value else max(right - 1, 0)
        near &= (surface.grid.places[:, k] >= left - 1) & (surface.grid.places[:, k] <= right + 1)
    return set(np.flatnonzero(near).tolist())


def _lower_hills(problem: Problem, surface: Surface, height: float) -> list[Floats]:
    tops = [
        climb(problem.log_likelihood, surface.start(node), problem.box)
        for node in surface.worth_climbing(height)[:MOST_HILLS]
    ]
    return [top[0] for top in tops if top is not None and top[1] < height - 1e-6]
