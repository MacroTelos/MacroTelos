"""Estimate at every past date in one sweep, to measure coverage on thousands of series.

The package fits one date at a time through the library, which takes about half a minute for one
long series. This does the same job for all dates together. It is used only to count how often
intervals hold the truth. The validation run applies both to a sample of series, and reports the
largest difference in any interval.
"""

import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from macrotelos.econometrics import airline, arma, damped_trend
from macrotelos.econometrics.airline import LOST, AirlineFits, twice_differenced
from macrotelos.econometrics.arma import ArmaFits
from macrotelos.econometrics.damped_trend import DampedTrendFits, DampedTrendProblem
from macrotelos.econometrics.likelihoods import (
    Positions,
    arma_likelihoods,
    damped_trend_likelihoods,
    gaussian,
)
from macrotelos.econometrics.search import Box, Floats
from macrotelos.forecasting.estimated import Estimated
from macrotelos.forecasting.models import History
from macrotelos.forecasting.sample import Sample

SPACING = 2.5e-4
REACH = 0.05
SETTLED = 1e-10  # stop when a step promises less than this
MOST_ROUNDS = 60
ROWS = 1500  # points worked out together, to limit memory

# Given points, one in each row, and a last position for each, return each log-likelihood.
Height = Callable[[Floats, Positions], Floats]


def airline_heights(w: Floats, points: Floats, ends: Positions) -> Floats:
    """Return exact log-likelihoods of the twice-differenced series.

    The 13 shocks before the sample are unknown. Every later shock is a linear function of them, so
    their best values, and the determinant, come from one small set of linear equations.
    """
    rows, n = len(points), int(ends.max()) + 1
    theta, seasonal = points[:, 0, None], points[:, 1, None]
    # Column 0 follows the figures. Each other column follows one shock before the sample.
    shocks = np.zeros((LOST + n, rows, 1 + LOST))
    for back in range(1, LOST + 1):
        shocks[LOST - back, :, back] = 1
    for t in range(n):
        now = LOST + t
        shocks[now] = -theta * shocks[now - 1] - seasonal * shocks[now - 12]
        shocks[now] -= theta * seasonal * shocks[now - 13]
        shocks[now, :, 0] += w[t]
    after = np.arange(n)[:, None] > ends
    shocks[LOST:][after] = 0
    by_row = shocks[LOST:].transpose(1, 0, 2)
    products = by_row.transpose(0, 2, 1) @ by_row
    inner = products[:, 1:, 1:] + np.eye(LOST)
    link = products[:, 1:, 0]
    best = np.linalg.solve(inner, link[:, :, None])[:, :, 0]
    squares = products[:, 0, 0] - np.sum(link * best, axis=1)
    size: Floats = np.linalg.slogdet(inner)[1].astype(np.float64)
    return gaussian((ends + 1).astype(np.float64), squares, size)


def climb_all(height: Height, starts: Floats, ends: Positions, box: Box) -> tuple[Floats, Floats]:
    """Climb from every start at once. Return the tops and their heights."""
    k = starts.shape[1]
    e = np.eye(k) * SPACING
    pairs = list(itertools.combinations(range(k), 2))
    signs = ((1, 1), (1, -1), (-1, 1), (-1, -1))
    corners = [a * e[i] + b * e[j] for i, j in pairs for a, b in signs]
    around = np.array([np.zeros(k), *e, *-e, *(e / 2), *(-e / 2), *corners])

    def measure(x: Floats, end: Positions) -> tuple[Floats, Floats, Floats]:
        points = (x[:, None, :] + around).reshape(-1, k)
        values = height(points, np.repeat(end, len(around))).reshape(len(x), -1)
        f, up, down = values[:, 0], values[:, 1 : k + 1], values[:, k + 1 : 2 * k + 1]
        close = (values[:, 2 * k + 1 : 3 * k + 1] - values[:, 3 * k + 1 : 4 * k + 1]) / SPACING
        slope = (4 * close - (up - down) / (2 * SPACING)) / 3
        curve = np.zeros((len(x), k, k))
        curve[:, range(k), range(k)] = (up - 2 * f[:, None] + down) / SPACING**2
        for p, (i, j) in enumerate(pairs):
            a, b, c, d = values[:, 4 * k + 1 + 4 * p : 4 * k + 5 + 4 * p].T
            curve[:, i, j] = curve[:, j, i] = (a - b - c + d) / (4 * SPACING**2)
        return f, slope, curve

    x, reach = box.clip(starts), np.full(len(starts), REACH)
    f, slope, curve = measure(x, ends)
    active = np.arange(len(x))
    for _ in range(MOST_ROUNDS):
        move, gain = _best_moves(slope[active], curve[active], x[active], box, reach[active])
        there = box.clip(x[active] + move)
        value, new_slope, new_curve = measure(there, ends[active])
        final = gain <= SETTLED
        better = value > f[active] - np.where(final, SETTLED, 0)
        up = active[better]
        x[up], f[up], slope[up], curve[up] = (
            part[better] for part in (there, value, new_slope, new_curve)
        )
        size = np.abs(move).max(axis=1)
        reach[active[~better]] = np.minimum(reach[active], size)[~better] / 4
        wide = better & (size > 0.9 * reach[active])
        reach[active[wide]] = np.minimum(2 * reach[active[wide]], 0.4)
        active = active[~final & (reach[active] > SETTLED)]
        if not len(active):
            break
    return x, f


def _best_moves(
    slope: Floats, curve: Floats, x: Floats, box: Box, reach: Floats
) -> tuple[Floats, Floats]:
    """For each row, find the highest point of the quadratic within reach and in the box."""
    k = x.shape[1]
    low, high = (
        np.maximum(box.lower - x, -reach[:, None]),
        np.minimum(box.upper - x, reach[:, None]),
    )
    best, gain = np.zeros(x.shape), np.zeros(len(x))
    for face in itertools.product((0, 1, 2), repeat=k):
        move = np.stack(
            [(np.zeros(len(x)), low[:, i], high[:, i])[s] for i, s in enumerate(face)], 1
        )
        free = [i for i, s in enumerate(face) if s == 0]
        if free:
            inner = curve[:, free][:, :, free]
            size = np.linalg.det(inner)
            inner[~(np.abs(size) > 1e-300)] = np.nan
            pull = slope[:, free] + np.einsum("nij,nj->ni", curve[:, free], move)
            with np.errstate(all="ignore"):
                move[:, free] = -np.linalg.solve(inner, pull[:, :, None])[:, :, 0]
        promise = np.sum(slope * move, 1) + np.einsum("ni,nij,nj->n", move, curve, move) / 2
        good = ((move >= low - 1e-15) & (move <= high + 1e-15)).all(axis=1) & (promise > gain)
        best[good], gain[good] = move[good], promise[good]
    return best, gain


class _Series:
    """One modelled series, with its likelihood for any point and any last position."""

    def __init__(self, model: Estimated, figures: Floats) -> None:
        fits, self.before = model._fits(figures)
        if not isinstance(fits, AirlineFits | ArmaFits | DampedTrendFits):
            raise TypeError(f"{model.name} needs no search, so nothing is gained here")
        self.fits = fits
        logs = 100 * np.log(figures)
        if isinstance(self.fits, AirlineFits):
            self.x, self.lost, self.box = twice_differenced(logs), LOST, airline.BOX
        elif isinstance(self.fits, ArmaFits):
            # The best mean has an exact formula, so only phi and theta are searched.
            whole = arma.BOX
            self.x, self.lost = np.diff(logs), 0
            self.box = Box(whole.lower[:2], whole.upper[:2])
        else:
            self.x, self.lost, self.box = figures, 0, damped_trend.BOX

    def height(self, points: Floats, ends: Positions) -> Floats:
        out = np.empty(len(points))
        order = np.argsort(ends, kind="stable")  # short samples together, so they stop early
        for first in range(0, len(points), ROWS):
            rows = order[first : first + ROWS]
            out[rows] = self._part(points[rows], ends[rows])
        return out

    def _part(self, points: Floats, ends: Positions) -> Floats:
        x, own = self.x[: ends.max() + 1], (np.arange(len(ends)), ends)
        if isinstance(self.fits, AirlineFits):
            return airline_heights(x, points, ends)
        if isinstance(self.fits, ArmaFits):
            return np.asarray(arma_likelihoods(x, points[:, 0], points[:, 1])[0][own])
        alpha, share, damping = points.T
        return np.asarray(damped_trend_likelihoods(x, alpha, alpha * share, damping)[own])

    def parameters(self, best: Floats, ends: Positions) -> Floats:
        """Add the parameters that have exact formulas."""
        if isinstance(self.fits, AirlineFits):
            return best
        if isinstance(self.fits, ArmaFits):
            means = arma_likelihoods(self.x, best[:, 0], best[:, 1])[1]
            return np.column_stack([best, means[np.arange(len(ends)), ends]])
        starts = [
            DampedTrendProblem(self.x[: end + 1]).solve(x)[1]
            for x, end in zip(best, ends, strict=True)
        ]
        alpha, share, damping = best.T
        return np.column_stack([alpha, alpha * share, damping, np.stack(starts)])


@dataclass(frozen=True)
class Fast:
    """A model from the package, with every past date estimated in one sweep."""

    model: Estimated

    @property
    def name(self) -> str:
        return self.model.name

    @property
    def version(self) -> str:
        return self.model.version

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return self.model.settings

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        """Do what `Estimated.forecasts` does, for a sample with no uncollected month."""
        series = _Series(self.model, sample.figures)
        positions = np.arange(since, len(sample))
        ends = positions - series.before
        starts, owners = [], []
        for row, end in enumerate(ends):
            surface = series.fits.surface(int(end))
            for node in surface.worth_climbing(-np.inf):
                starts.append(surface.grid.nodes[node])
                owners.append(row)
        owner = np.array(owners)
        in_x = ends - series.lost
        tops, heights = climb_all(series.height, np.array(starts), in_x[owner], series.box)
        best = np.empty((len(ends), tops.shape[1]))
        for row in range(len(ends)):
            mine = np.flatnonzero(owner == row)
            best[row] = tops[mine[np.argmax(heights[mine])]]
        found = series.parameters(best, in_x)
        path = series.fits.forecasts(found, ends, max(steps))
        target = self.model._in_target_units(sample.figures, positions, path)
        values = np.full((len(steps), len(sample)), np.nan)
        values[:, positions] = target[:, np.array(steps) - 1].T
        return History(values)
