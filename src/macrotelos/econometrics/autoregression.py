"""Autoregression with a constant, by least squares, with the lag chosen by BIC."""

import numpy as np

from macrotelos.core.errors import CannotForecastError
from macrotelos.econometrics.estimation import LEAST_SPREAD, Fitted
from macrotelos.econometrics.likelihoods import Positions
from macrotelos.econometrics.search import Floats

LEAST_PIVOT = 1e-10  # relative size below which a lag repeats what earlier ones already say


def fit_autoregression(x: Floats, most_lags: int) -> Floats:
    """Return the constant and the coefficients of lags 1 to k. The lag k is chosen by BIC.

    The first `most_lags` figures are held back for every candidate, so all are compared on the
    same sample. BIC is n ln(squares / n) + (k + 1) ln n. A tie goes to the smaller lag.
    """
    if float(x.std()) < LEAST_SPREAD:
        raise CannotForecastError("the figures never change, so there is nothing to estimate")
    n = len(x) - most_lags
    if n <= most_lags + 1:
        raise CannotForecastError(f"{len(x)} figures are too few for {most_lags} lags")
    y = x[most_lags:]
    columns = [np.ones(n), *(x[most_lags - lag : len(x) - lag] for lag in range(1, most_lags + 1))]
    # One decomposition serves every lag, because each candidate adds one column to the last.
    q, r = np.linalg.qr(np.stack(columns, axis=1))
    parts = q.T @ y
    unexplained = float(np.sum((y - q @ parts) ** 2))
    squares = unexplained + np.append(np.cumsum(parts[:0:-1] ** 2)[::-1], 0.0)
    sizes = np.abs(np.diag(r))
    usable = int(np.argmax(np.append(sizes < LEAST_PIVOT * sizes.max(), True)))
    with np.errstate(divide="ignore"):
        bic = n * np.log(squares / n) + (np.arange(most_lags + 1) + 1) * np.log(n)
    lag = int(np.argmin(bic[:usable]))
    return np.asarray(np.linalg.solve(r[: lag + 1, : lag + 1], parts[: lag + 1]))


def autoregression_forecasts(recent: Floats, coefficients: Floats, steps: int) -> Floats:
    """Forecast step by step, each step feeding the next. Every row is a separate forecast.

    `recent` holds the latest figures, newest first. `coefficients` holds the constant, then one
    column for each lag, with zeros for lags that are not used.
    """
    history = [recent[:, j] for j in range(recent.shape[1])]
    out = np.empty((len(recent), steps))
    for step in range(steps):
        value = coefficients[:, 0].copy()
        for lag, figure in enumerate(history):
            value += coefficients[:, lag + 1] * figure
        out[:, step] = value
        history = [value, *history[:-1]]
    return out


class AutoregressionFits:
    """Every sample that starts with the first figure of one series."""

    def __init__(self, x: Floats, most_lags: int) -> None:
        self._x, self._most = x, most_lags

    def fit(self, end: int) -> Fitted:
        """Choose the lag and estimate, on the figures up to and including position `end`."""
        found = fit_autoregression(self._x[: end + 1], self._most)
        return Fitted(np.append(found, np.zeros(self._most + 1 - len(found))))

    def describe(self, parameters: Floats) -> dict[str, float]:
        """Name the constant and the coefficient of each lag in use."""
        used = np.trim_zeros(parameters[1:], "b").tolist()
        lags = {f"lag_{i}": value for i, value in enumerate(used, start=1)}
        return {"constant": float(parameters[0]), **lags}

    def forecasts(self, parameters: Floats, ends: Positions, steps: int) -> Floats:
        """Forecast the figures after each position in `ends`, with one row of parameters each."""
        recent = np.stack([self._x[ends - back] for back in range(self._most)], axis=1)
        return autoregression_forecasts(recent, parameters, steps)
