"""Seasonal ARIMA (0,1,1)(0,1,1)12, the "airline" model, for monthly prices.

w(t) = e(t) + theta e(t-1) + seasonal e(t-12) + theta seasonal e(t-13)

Here w is the figure after a 1-month and a 12-month difference. There is no constant.
"""

import warnings

import numpy as np
from statsmodels.tsa.statespace.sarimax import SARIMAX

from macrotelos.core.errors import CannotForecastError
from macrotelos.econometrics.estimation import (
    LEAST_SPREAD,
    LIBRARY_STEPS,
    Fitted,
    Grid,
    Surface,
    estimate,
)
from macrotelos.econometrics.likelihoods import (
    Positions,
    moving_average_forecasts,
    moving_average_likelihoods,
)
from macrotelos.econometrics.search import Box, Floats

LOST = 13  # figures used up by the two differences
BOX = Box(np.array([-1.0, -1.0]), np.array([1.0, 1.0]))
_CLOSER_AT_THE_ENDS = np.sin(np.pi / 2 * np.arange(-20, 21) / 20)
GRID = Grid((_CLOSER_AT_THE_ENDS, _CLOSER_AT_THE_ENDS))


def twice_differenced(p: Floats) -> Floats:
    """Take the 12-month difference, then the 1-month difference."""
    return np.asarray(np.diff(p[12:] - p[:-12]))


def moving_average_terms(parameters: Floats) -> Floats:
    """Multiply out the two moving-average parts into 13 terms, one row for each model."""
    theta, seasonal = parameters.T
    terms = np.zeros((len(theta), LOST))
    terms[:, 0], terms[:, 11], terms[:, 12] = theta, seasonal, theta * seasonal
    return terms


class AirlineProblem:
    """The model and one twice-differenced sample, as the library sees them."""

    box = BOX

    def __init__(self, w: Floats) -> None:
        if float(w.std()) < LEAST_SPREAD:
            raise CannotForecastError("the figures never change, so there is nothing to estimate")
        self._model = SARIMAX(
            w, order=(0, 0, 1), seasonal_order=(0, 0, 1, 12), concentrate_scale=True
        )

    def log_likelihood(self, x: Floats) -> float:
        return float(self._model.loglike(x))

    def library_answer(self) -> Floats:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = self._model.fit(disp=False, maxiter=LIBRARY_STEPS)
        return np.array(fit.params)


class AirlineFits:
    """Every sample that starts with the first figure of one series."""

    def __init__(self, p: Floats) -> None:
        self._p, self._w = p, twice_differenced(p)
        self._values = moving_average_likelihoods(self._w, moving_average_terms(GRID.nodes))

    def surface(self, end: int) -> Surface:
        """Return the log-likelihood over the whole grid, for the figures up to `end`."""
        return Surface(GRID, self._values[:, end - LOST], lambda node: np.array(GRID.nodes[node]))

    def fit(self, end: int) -> Fitted:
        """Estimate on the figures up to and including position `end`."""
        found = estimate(AirlineProblem(self._w[: end - LOST + 1]), self.surface(end))
        return Fitted(found.parameters, found)

    def describe(self, parameters: Floats) -> dict[str, float]:
        """Name the parameters, which have no units."""
        return dict(zip(("theta", "seasonal_theta"), parameters.tolist(), strict=True))

    def forecasts(self, parameters: Floats, ends: Positions, steps: int) -> Floats:
        """Forecast the figures after each position in `ends`, with one row of parameters each."""
        ahead = moving_average_forecasts(self._w, moving_average_terms(parameters), ends - LOST)
        known = np.stack([self._p[ends - back] for back in range(LOST - 1, -1, -1)], axis=1)
        path = np.concatenate([known, np.empty((len(ends), steps))], axis=1)
        for step in range(steps):
            now = LOST + step
            change = ahead[:, step] if step < LOST else 0.0
            path[:, now] = path[:, now - 1] + path[:, now - 12] - path[:, now - 13] + change
        return path[:, LOST:]
