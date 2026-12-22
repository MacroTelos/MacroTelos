"""A second way to estimate each model, to judge the first. It shares no code with the package.

- The likelihood comes from the covariance matrix of the figures, not from a Kalman filter. For the
  damped trend it is a plain loop over the smoothing equations.
- The search is a dense grid, then Nelder-Mead from up to eight separate peaks. Each search is
  restarted until it stops improving. Angles stand in for the parameters, so no limit gets in the
  way: a limit is simply the top of a sine curve.
"""

import itertools
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
from scipy.linalg import cholesky_banded, solve_banded
from scipy.optimize import minimize

from macrotelos.econometrics.search import Floats

PEAKS = 8
MOST_RESTARTS = 30


class Reference(Protocol):
    """One model and one series. `x` holds the same parameters that the package searches."""

    low: Floats
    high: Floats
    spread: float  # the size of the errors, set by `log_likelihood` at the last point tried

    def log_likelihood(self, x: Floats) -> float: ...

    def grid(self) -> tuple[list[Floats], Floats]:
        """Return the grid's axes and the log-likelihood at every point."""
        ...

    def forecasts(self, x: Floats, steps: int) -> Floats: ...


def _value(n: int, squares: float, log_size: float) -> float:
    return float(-0.5 * (n * np.log(2 * np.pi * squares / n) + n + log_size))


class _Banded:
    """Solve with a covariance matrix that is zero far from its diagonal."""

    def __init__(self, bands: Floats) -> None:
        self.width = len(bands) - 1
        self.lower = cholesky_banded(bands, lower=True)
        self.log_size = 2 * float(np.log(self.lower[0]).sum())

    def whiten(self, y: Floats) -> Floats:
        return np.asarray(solve_banded((self.width, 0), self.lower, y))

    def solve(self, y: Floats) -> Floats:
        half = self.whiten(y)
        upper = np.zeros_like(self.lower)
        for k in range(self.width + 1):
            upper[self.width - k, k:] = self.lower[k, : self.lower.shape[1] - k]
        return np.asarray(solve_banded((0, self.width), upper, half))


def _angles(count: int) -> Floats:
    """Spread points over [-1, 1], ends included, and closer together near the ends."""
    return np.asarray(-np.cos(np.pi * np.arange(count) / (count - 1)))


class AirlineReference:
    """The airline model, given 100 x log prices."""

    low, high = np.array([-1.0, -1.0]), np.array([1.0, 1.0])

    def __init__(self, p: Floats) -> None:
        self.p = p
        yearly = np.array([p[t] - p[t - 12] for t in range(12, len(p))])
        self.w = np.array([yearly[t] - yearly[t - 1] for t in range(1, len(yearly))])
        self.spread = np.nan

    @staticmethod
    def covariances(x: Floats) -> Floats:
        """Return the covariance at lags 0 to 13, over the error variance."""
        theta, seasonal = float(x[0]), float(x[1])
        c = np.zeros(14)
        c[0], c[1], c[12], c[13] = 1.0, theta, seasonal, theta * seasonal
        return np.array([sum(c[i] * c[i + k] for i in range(14 - k)) for k in range(14)])

    def _solver(self, x: Floats) -> _Banded:
        return _Banded(np.repeat(self.covariances(x)[:, None], len(self.w), axis=1))

    def log_likelihood(self, x: Floats) -> float:
        solver = self._solver(x)
        squares = float((solver.whiten(self.w) ** 2).sum())
        self.spread = np.sqrt(squares / len(self.w))
        return _value(len(self.w), squares, solver.log_size)

    def grid(self) -> tuple[list[Floats], Floats]:
        axes = [_angles(56), _angles(56)]
        points = itertools.product(*axes)
        return axes, np.array([self.log_likelihood(np.array(point)) for point in points])

    def forecasts(self, x: Floats, steps: int) -> Floats:
        """Forecast the 12-month change."""
        weights = self._solver(x).solve(self.w)
        g = self.covariances(x)
        path = list(self.p)
        for h in range(1, steps + 1):
            change = sum(g[h + back] * weights[-1 - back] for back in range(max(0, 14 - h)))
            path.append(path[-1] + path[-12] - path[-13] + change)
        return np.array([path[t] - path[t - 12] for t in range(len(self.p), len(path))])


class ArmaReference:
    """ARMA(1,1) around a mean. The third parameter is the mean over the standard deviation."""

    low, high = np.array([-0.99, -1.0]), np.array([0.99, 1.0])

    def __init__(self, x: Floats) -> None:
        self.x = x
        self.unit = float(np.sqrt(np.mean((x - np.mean(x)) ** 2)))
        self.spread = np.nan

    def _parts(self, x: Floats) -> tuple[_Banded, Floats, Floats]:
        """Take phi out: x(t) - phi x(t-1) is a moving average, linked to its neighbour only."""
        phi, theta = float(x[0]), float(x[1])
        n = len(self.x)
        bands = np.empty((2, n))
        bands[0], bands[1] = 1 + theta**2, theta
        bands[0, 0] = (1 + 2 * phi * theta + theta**2) / (1 - phi**2)
        y = np.append(self.x[0], self.x[1:] - phi * self.x[:-1])
        ones = np.append(1.0, np.full(n - 1, 1 - phi))
        return _Banded(bands), y, ones

    def best_mean(self, x: Floats) -> float:
        solver, y, ones = self._parts(x)
        a, b = solver.whiten(y), solver.whiten(ones)
        return float((a * b).sum() / (b * b).sum())

    def log_likelihood(self, x: Floats) -> float:
        solver, y, ones = self._parts(x)
        mean = x[2] * self.unit if len(x) > 2 else self.best_mean(x)
        squares = float((solver.whiten(y - mean * ones) ** 2).sum())
        self.spread = np.sqrt(squares / len(y))
        return _value(len(y), squares, solver.log_size)

    def grid(self) -> tuple[list[Floats], Floats]:
        axes = [0.99 * _angles(64), _angles(64)]
        points = itertools.product(*axes)
        return axes, np.array([self.log_likelihood(np.array(point)) for point in points])

    def forecasts(self, x: Floats, steps: int) -> Floats:
        solver, y, ones = self._parts(x)
        mean = x[2] * self.unit if len(x) > 2 else self.best_mean(x)
        newest_error = solver.solve(y - mean * ones)[-1]
        ahead = x[0] * (self.x[-1] - mean) + x[1] * newest_error
        return np.array([mean + ahead * x[0] ** h for h in range(steps)])


class DampedReference:
    """Damped-trend smoothing. The parameters are alpha, beta / alpha and the damping."""

    low, high = np.array([1.5e-8, 0.0, 0.8]), np.array([1.0, 1.0, 0.98])

    def __init__(self, y: Floats) -> None:
        self.y = y
        self.spread = np.nan

    def _run(self, x: Floats) -> tuple[Any, Any, Any, tuple[Any, Any]]:
        """Follow the equations from three starts at once, to find the best starting values.

        Works on plain numbers for one point, and on arrays for a whole grid.
        """
        alpha, share, damping = x.tolist() if x.ndim == 1 else x
        tilt = alpha * alpha * share
        level_a = level_c = trend_a = trend_b = 0.0 * alpha
        level_b = trend_c = 0.0 * alpha + 1.0
        aa = ab = ac = bb = bc = cc = 0.0 * alpha
        for figure in self.y.tolist():
            guess_a = level_a + damping * trend_a
            guess_b = level_b + damping * trend_b
            guess_c = level_c + damping * trend_c
            a, b, c = figure - guess_a, -guess_b, -guess_c
            level_a, trend_a = guess_a + alpha * a, damping * trend_a + tilt * a
            level_b, trend_b = guess_b + alpha * b, damping * trend_b + tilt * b
            level_c, trend_c = guess_c + alpha * c, damping * trend_c + tilt * c
            aa, ab, ac = aa + a * a, ab + a * b, ac + a * c
            bb, bc, cc = bb + b * b, bc + b * c, cc + c * c
        size = bb * cc - bc * bc
        with np.errstate(all="ignore"):
            level = np.divide(ac * bc - ab * cc, size)
            trend = np.divide(ab * bc - ac * bb, size)
        squares = aa + level * ab + trend * ac
        ends = (
            level_a + level * level_b + trend * level_c,
            trend_a + level * trend_b + trend * trend_c,
        )
        return squares, level, trend, ends

    def log_likelihood(self, x: Floats) -> float:
        squares = float(self._run(x)[0])
        self.spread = np.sqrt(squares / len(self.y))
        return _value(len(self.y), squares, 0.0)

    def start(self, x: Floats) -> tuple[float, float]:
        """Return the best starting level and trend."""
        _, level, trend, _ = self._run(x)
        return float(level), float(trend)

    def grid(self) -> tuple[list[Floats], Floats]:
        axes = [(1 + _angles(25)) / 2, (1 + _angles(25)) / 2, np.linspace(0.8, 0.98, 7)]
        axes[0][0] = 1.5e-8
        axes[1] = axes[1] ** 1.5  # more points where beta is small
        mesh = np.stack([m.ravel() for m in np.meshgrid(*axes, indexing="ij")])
        squares = self._run(mesh)[0]
        n = len(self.y)
        with np.errstate(all="ignore"):
            return axes, np.asarray(-0.5 * n * (np.log(2 * np.pi * squares / n) + 1))

    def forecasts(self, x: Floats, steps: int) -> Floats:
        level, trend = self._run(x)[3]
        out = []
        for _ in range(steps):
            trend = x[2] * trend
            level = level + trend
            out.append(float(level))
        return np.array(out)


@dataclass(frozen=True)
class Best:
    """The highest point that the reference search found."""

    parameters: Floats
    log_likelihood: float
    short: bool  # the package had found a higher one, so the search started again from there


def _to_angles(x: Floats, low: Floats, high: Floats) -> Floats:
    return np.asarray(np.arcsin(np.clip(2 * (x - low) / (high - low) - 1, -1, 1)))


def _from_angles(u: Floats, low: Floats, high: Floats) -> Floats:
    return np.asarray(low + (high - low) * (1 + np.sin(u)) / 2)


def _improve(model: Reference, x: Floats) -> tuple[Floats, float]:
    """Run Nelder-Mead again and again from where it stopped, until that gains nothing."""

    def depth(u: Floats) -> float:
        value = model.log_likelihood(_from_angles(u, model.low, model.high))
        return -value if np.isfinite(value) else np.inf

    u = _to_angles(x, model.low, model.high)
    best = depth(u)
    for _ in range(MOST_RESTARTS):
        simplex = np.vstack([u, u + 0.05 * np.eye(len(u))])
        found = minimize(
            depth,
            u,
            method="Nelder-Mead",
            options={
                "initial_simplex": simplex,
                "xatol": 1e-9,
                "fatol": 1e-12,
                "maxiter": 5000,
                "maxfev": 5000,
            },
        )
        gain = best - float(found.fun)
        if gain > 0:
            u, best = np.asarray(found.x), float(found.fun)
        if gain < 1e-10:
            break
    return _from_angles(u, model.low, model.high), -best


def search(model: Reference, rival: Floats) -> Best:
    """Find the best parameters without help. Then see whether the package's own answer is better.

    `rival` holds the package's parameters. If the reference's own likelihood is higher there, the
    search starts again from that point, and the result is marked as short.
    """
    axes, values = model.grid()
    shaped = np.where(np.isfinite(values), values, -np.inf).reshape([len(a) for a in axes])
    peaks = []
    for place in np.ndindex(*shaped.shape):
        window = tuple(slice(max(i - 1, 0), i + 2) for i in place)
        if np.isfinite(shaped[place]) and shaped[place] >= shaped[window].max():
            peaks.append((-shaped[place], place))
    starts = [
        np.array([a[i] for a, i in zip(axes, place, strict=True)])
        for _, place in sorted(peaks)[:PEAKS]
    ]
    x, value = max((_improve(model, start) for start in starts), key=lambda found: found[1])
    rival = rival[: len(model.low)]
    if model.log_likelihood(rival) > value + 1e-6:
        x, value = _improve(model, rival)
        return Best(x, value, short=True)
    return Best(x, value, short=False)
