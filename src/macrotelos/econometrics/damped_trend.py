"""Exponential smoothing with a damped trend and additive errors, for the unemployment rate.

forecast(t) = level(t-1) + damping trend(t-1), and e(t) is the figure minus that
level(t) = forecast(t) + alpha e(t)
trend(t) = damping trend(t-1) + alpha beta e(t)

The search uses alpha, the share beta / alpha, and the damping. The library keeps beta at or below
alpha, so the share lies between 0 and 1. The starting level and trend have exact best values.
"""

import warnings
from dataclasses import replace

import numpy as np
from scipy.signal import lfilter
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from macrotelos.core.errors import CannotForecastError
from macrotelos.econometrics.estimation import (
    AT_LIMIT,
    LEAST_SPREAD,
    LIBRARY_STEPS,
    Fitted,
    Grid,
    Surface,
    estimate,
)
from macrotelos.econometrics.likelihoods import (
    Positions,
    damped_trend_forecasts,
    damped_trend_likelihoods,
    gaussian,
)
from macrotelos.econometrics.search import Box, Floats

LEAST_ALPHA = 1.5e-8  # the library's own limit, in place of zero
DAMPING = (0.8, 0.98)
BOX = Box(np.array([LEAST_ALPHA, 0, DAMPING[0]]), np.array([1, 1, DAMPING[1]]))
_ALPHAS = np.array([LEAST_ALPHA, 0.03, *np.linspace(0.08, 0.92, 15), 0.95, 0.98, 1])
_SHARES = np.array(
    [float(v) for v in "0 .005 .012 .022 .035 .052 .075 .105 .145 .2 .28 .39 .54 .75 1".split()]
)
GRID = Grid((_ALPHAS, _SHARES, np.linspace(*DAMPING, 7)), try_limits=True)


class DampedTrendProblem:
    """The model and one sample.

    The library can only judge parameters by building a new model for each starting level and trend.
    So the likelihood here is our own, by a second route: as filters, not as a loop over dates.
    Tests compare it with the library.
    """

    box = BOX

    def __init__(self, y: Floats) -> None:
        if float(y.std()) < LEAST_SPREAD:
            raise CannotForecastError("the figures never change, so there is nothing to estimate")
        self._y = y
        self._first = np.zeros(len(y))
        self._first[0] = 1

    def solve(self, x: Floats) -> tuple[float, Floats]:
        """Return the sum of squared errors, and the starting level and trend that give it."""
        alpha, share, damping = (float(v) for v in x)
        beta = alpha * share
        # The two rows of the matrix that carries level and trend from one date to the next.
        a, b = 1 - alpha, damping * (1 - alpha)
        c, d = -alpha * beta, damping * (1 - alpha * beta)
        below = [1.0, -(a + d), damping * (1 - alpha)]
        errors = lfilter([1.0, -(1 + damping), damping], below, self._y)
        by_level = lfilter([1.0, a + damping * c + below[1]], below, self._first)
        by_trend = lfilter([damping, b + damping * d + below[1] * damping], below, self._first)

        def total(p: Floats, q: Floats) -> float:
            return float(np.sum(p * q))

        ll, lt, tt = (
            total(by_level, by_level),
            total(by_level, by_trend),
            total(by_trend, by_trend),
        )
        el, et = total(errors, by_level), total(errors, by_trend)
        size = ll * tt - lt**2
        with np.errstate(all="ignore"):
            start = np.array([el * tt - et * lt, et * ll - el * lt]) / size
        rest = errors - start[0] * by_level - start[1] * by_trend
        return total(rest, rest), start

    def log_likelihood(self, x: Floats) -> float:
        return float(gaussian(len(self._y), np.array(self.solve(x)[0])))

    def library_answer(self) -> Floats:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                self._y,
                trend="add",
                damped_trend=True,
                initialization_method="estimated",
                bounds={"damping_trend": DAMPING},
            )
            found = model.fit(minimize_kwargs={"options": {"maxiter": LIBRARY_STEPS}}).params
        alpha = float(found["smoothing_level"])
        share = float(found["smoothing_trend"]) / alpha if alpha > 0 else 0.0
        return np.array([alpha, share, float(found["damping_trend"])])


class DampedTrendFits:
    """Every sample that starts with the first figure of one series."""

    def __init__(self, y: Floats) -> None:
        self._y = y
        alpha, share, damping = GRID.nodes.T
        self._values = damped_trend_likelihoods(y, alpha, alpha * share, damping)

    def surface(self, end: int) -> Surface:
        """Return the log-likelihood over the whole grid, for the figures up to `end`."""
        return Surface(GRID, self._values[:, end], lambda node: np.array(GRID.nodes[node]))

    def fit(self, end: int) -> Fitted:
        """Estimate on the figures up to and including position `end`."""
        problem = DampedTrendProblem(self._y[: end + 1])
        found = estimate(problem, self.surface(end))
        alpha, share, damping = found.parameters
        if alpha - LEAST_ALPHA < AT_LIMIT:
            # The share then changes nothing. Its curvature is not measured when it sits at a limit.
            found = replace(found, weakly_identified=True)
        _, start = problem.solve(found.parameters)
        return Fitted(np.array([alpha, alpha * share, damping, *start]), found)

    def describe(self, parameters: Floats) -> dict[str, float]:
        """Name the parameters. The starting level and trend are in the units of the figures."""
        names = ("alpha", "beta", "damping", "start_level", "start_trend")
        return dict(zip(names, parameters.tolist(), strict=True))

    def forecasts(self, parameters: Floats, ends: Positions, steps: int) -> Floats:
        """Forecast the figures after each position in `ends`, with one row of parameters each."""
        alpha, beta, damping, level, trend = parameters.T
        smoothing = (alpha, beta, damping)
        return damped_trend_forecasts(self._y, smoothing, (level, trend), ends, steps)
