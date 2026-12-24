"""ARMA(1,1) around a mean, for quarterly growth.

x(t) - mean = phi (x(t-1) - mean) + e(t) + theta e(t-1)

The search uses phi, theta, and the mean in units of the sample's standard deviation.
"""

import warnings

import numpy as np
from statsmodels.tsa.arima.model import ARIMA

from macrotelos.core.errors import CannotForecastError
from macrotelos.econometrics.estimation import (
    LEAST_SPREAD,
    LIBRARY_STEPS,
    Fitted,
    Grid,
    Surface,
    estimate,
)
from macrotelos.econometrics.likelihoods import Positions, arma_forecasts, arma_likelihoods
from macrotelos.econometrics.search import Box, Floats

MOST_PHI = 0.99  # half a shock is then left after 69 quarters
BOX = Box(np.array([-MOST_PHI, -1, -np.inf]), np.array([MOST_PHI, 1, np.inf]))
_CLOSER_AT_THE_ENDS = np.sin(np.pi / 2 * np.arange(-20, 21) / 20)
GRID = Grid((MOST_PHI * _CLOSER_AT_THE_ENDS, _CLOSER_AT_THE_ENDS))


class ArmaProblem:
    """The model and one sample, as the library sees them."""

    box = BOX

    def __init__(self, x: Floats) -> None:
        self.spread = float(x.std())
        if self.spread < LEAST_SPREAD:
            raise CannotForecastError("the figures never change, so there is nothing to estimate")
        self._model = ARIMA(x, order=(1, 0, 1), concentrate_scale=True)

    def log_likelihood(self, x: Floats) -> float:
        return float(self._model.loglike(np.array([x[2] * self.spread, x[0], x[1]])))

    def library_answer(self) -> Floats:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = self._model.fit(method_kwargs={"maxiter": LIBRARY_STEPS})
        mean, phi, theta = fit.params
        return np.array([phi, theta, mean / self.spread])


class ArmaFits:
    """Every sample that starts with the first figure of one series."""

    def __init__(self, x: Floats) -> None:
        self._x = x
        self._values, self._means = arma_likelihoods(x, GRID.nodes[:, 0], GRID.nodes[:, 1])

    def surface(self, end: int) -> Surface:
        """Return the log-likelihood over the whole grid, for the figures up to `end`."""
        spread = float(self._x[: end + 1].std())

        def start(node: int) -> Floats:
            return np.append(GRID.nodes[node], self._means[node, end] / spread)

        return Surface(GRID, self._values[:, end], start)

    def fit(self, end: int) -> Fitted:
        """Estimate on the figures up to and including position `end`."""
        problem = ArmaProblem(self._x[: end + 1])
        found = estimate(problem, self.surface(end))
        phi, theta, mean = found.parameters
        return Fitted(np.array([phi, theta, mean * problem.spread]), found)

    def describe(self, parameters: Floats) -> dict[str, float]:
        """Name the parameters. The mean is in the units of the figures."""
        return dict(zip(("phi", "theta", "mean"), parameters.tolist(), strict=True))

    def forecasts(self, parameters: Floats, ends: Positions, steps: int) -> Floats:
        """Forecast the figures after each position in `ends`, with one row of parameters each."""
        phi, theta, mean = parameters.T
        return arma_forecasts(self._x, (phi, theta, mean), ends, steps)
