"""Exact Gaussian likelihoods and forecasts, written from the models' equations.

Each function takes many parameter values at once and runs once through the series. The answer at
position `t` uses figures up to `t` only, so one pass gives the likelihood of every shorter sample.
The error variance, the mean and the starting values are replaced by their best values, which have
exact formulas. This code is separate from the library that estimates the models, so an error in
either one shows as a disagreement.

No matrix library is used. Results must not depend on how many parameter values run together.
"""

from collections.abc import Iterator

import numpy as np
import numpy.typing as npt

from macrotelos.econometrics.search import Floats

Positions = npt.NDArray[np.int64]
LOG_2PI = float(np.log(2 * np.pi))


def gaussian(n: Floats | int, squares: Floats, log_variances: Floats | float = 0.0) -> Floats:
    """Return the log-likelihood with the error variance at its best value, `squares / n`."""
    with np.errstate(all="ignore"):
        value = -0.5 * (n * LOG_2PI + n * np.log(squares / n) + n + log_variances)
    return np.asarray(value, dtype=np.float64)


# Moving average with q terms and no mean: w(t) = e(t) + c1 e(t-1) + ... + cq e(t-q)


def _moving_average(w: Floats, terms: Floats) -> Iterator[tuple[Floats, Floats]]:
    """Run the Kalman filter, with one model for each row of `terms`.

    After each figure, yields the log-likelihood so far and the forecasts of the next q figures.
    """
    rows, q = terms.shape
    m = q + 1
    loads = np.concatenate([np.ones((rows, 1)), terms], axis=1)
    shock = loads[:, :, None] * loads[:, None, :]
    spread = np.zeros((rows, m + 1, m + 1))
    for j in range(m):
        spread[:, : m - j, : m - j] += shock[:, j:, j:]
    ahead = np.zeros((rows, m + 1))
    logs, squares = np.zeros(rows), np.zeros(rows)
    for t, figure in enumerate(w):
        variance = spread[:, 0, 0].copy()
        surprise = figure - ahead[:, 0]
        logs += np.log(variance)
        squares += surprise * surprise / variance
        link = spread[:, 1:, 0].copy()
        ahead[:, :m] = ahead[:, 1:] + link * (surprise / variance)[:, None]
        known = link[:, :, None] * link[:, None, :] / variance[:, None, None]
        spread[:, :m, :m] = spread[:, 1:, 1:] + shock - known
        yield gaussian(t + 1, squares, logs), ahead[:, :q]


def moving_average_likelihoods(w: Floats, terms: Floats) -> Floats:
    """Return the log-likelihood of each model (row) on the figures up to each position (column)."""
    return np.stack([value for value, _ in _moving_average(w, terms)], axis=1)


def moving_average_forecasts(w: Floats, terms: Floats, ends: Positions) -> Floats:
    """Forecast the next q figures after position `ends[i]`, using the terms in row `i`."""
    out = np.empty(terms.shape)
    for t, (_, ahead) in enumerate(_moving_average(w, terms)):
        rows = ends == t
        out[rows] = ahead[rows]
    return out


# ARMA(1,1) around a mean: x(t) - mean = phi (x(t-1) - mean) + e(t) + theta e(t-1)


def _arma(x: Floats, phi: Floats, theta: Floats) -> Iterator[tuple[Floats, Floats, Floats, Floats]]:
    """Run the Kalman filter on the figures and on a series of ones, to separate the mean.

    After each figure, yields the log-likelihood so far, the best mean, and the forecast of the
    next figure from each of the two runs.
    """
    rows = len(phi)
    extra = (phi + theta) ** 2 / (1 - phi**2)  # variance of the predictable part, over e's
    ahead, ones = np.zeros(rows), np.zeros(rows)
    logs, xx, x1, one = np.zeros(rows), np.zeros(rows), np.zeros(rows), np.zeros(rows)
    for t, figure in enumerate(x):
        variance = extra + 1
        surprise, unit = figure - ahead, 1 - ones
        logs += np.log(variance)
        xx += surprise * surprise / variance
        x1 += surprise * unit / variance
        one += unit * unit / variance
        mean = x1 / one
        gain = (phi * extra + phi + theta) / variance
        ahead = phi * ahead + gain * surprise
        ones = phi * ones + gain * unit
        extra = phi * phi * extra + (phi + theta) ** 2 - gain * gain * variance
        yield gaussian(t + 1, xx - x1 * mean, logs), mean, ahead, ones


def arma_likelihoods(x: Floats, phi: Floats, theta: Floats) -> tuple[Floats, Floats]:
    """Return the log-likelihood and the best mean, by model (row) and last position (column)."""
    found = [(value, mean) for value, mean, _, _ in _arma(x, phi, theta)]
    return np.stack([v for v, _ in found], axis=1), np.stack([m for _, m in found], axis=1)


def arma_forecasts(
    x: Floats, parameters: tuple[Floats, Floats, Floats], ends: Positions, steps: int
) -> Floats:
    """Forecast the `steps` figures after position `ends[i]`, using the parameters in entry `i`.

    `parameters` holds phi, theta and the mean.
    """
    phi, theta, mean = parameters
    gap = np.empty(len(phi))
    for t, (_, _, ahead, ones) in enumerate(_arma(x, phi, theta)):
        rows = ends == t
        gap[rows] = (ahead - mean * ones)[rows]
    out = np.empty((len(phi), steps))
    for step in range(steps):
        out[:, step] = mean + gap
        gap = gap * phi
    return out


# Damped trend: level(t) = f(t) + alpha e(t) and trend(t) = damping trend(t-1) + alpha beta e(t),
# where f(t) = level(t-1) + damping trend(t-1) is the forecast and e(t) = y(t) - f(t)


def damped_trend_likelihoods(y: Floats, alpha: Floats, beta: Floats, damping: Floats) -> Floats:
    """Return the log-likelihood of each model (row) on the figures up to each position (column).

    The starting level and trend are set by least squares, for each position separately.
    """

    def errors(figures: Floats, level: float, trend: float) -> Floats:
        out = np.empty((len(alpha), len(y)))
        levels, trends = np.full(len(alpha), level), np.full(len(alpha), trend)
        for t, figure in enumerate(figures):
            forecast = levels + damping * trends
            out[:, t] = figure - forecast
            levels = forecast + alpha * out[:, t]
            trends = damping * trends + alpha * beta * out[:, t]
        return out

    nothing = np.zeros(len(y))
    base = errors(y, 0, 0)
    by_level, by_trend = -errors(nothing, 1, 0), -errors(nothing, 0, 1)

    def total(a: Floats, b: Floats) -> Floats:
        return np.asarray(np.cumsum(a * b, axis=1))

    ll, lt, tt = total(by_level, by_level), total(by_level, by_trend), total(by_trend, by_trend)
    bl, bt = total(base, by_level), total(base, by_trend)
    with np.errstate(all="ignore"):
        size = ll * tt - lt**2
        level, trend = (bl * tt - bt * lt) / size, (bt * ll - bl * lt) / size
        squares = total(base, base) - level * bl - trend * bt
    return gaussian(np.arange(1, len(y) + 1, dtype=np.float64), squares)


def damped_trend_forecasts(
    y: Floats,
    smoothing: tuple[Floats, Floats, Floats],
    start: tuple[Floats, Floats],
    ends: Positions,
    steps: int,
) -> Floats:
    """Forecast the `steps` figures after position `ends[i]`, using the parameters in entry `i`.

    `smoothing` holds alpha, beta and the damping. `start` holds the level and trend before the
    first figure.
    """
    alpha, beta, damping = smoothing
    level, trend = start
    out = np.empty((len(alpha), steps))
    for t, figure in enumerate(y):
        forecast = level + damping * trend
        error = figure - forecast
        level = forecast + alpha * error
        trend = damping * trend + alpha * beta * error
        rows = ends == t
        if rows.any():
            reached, rise = level[rows], trend[rows]
            for step in range(steps):
                rise = rise * damping[rows]
                reached = reached + rise
                out[rows, step] = reached
    return out
