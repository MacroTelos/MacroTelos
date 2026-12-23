"""Estimate a model by maximum likelihood, and refuse an answer that is not the best one.

A library's optimiser can stop early, or on a lower hill, without any warning. So its answer is only
the starting point. The declared procedure is the same for every fit, and uses no randomness:

1. The library's own fit, with its default starting values.
2. A climb from there to the top of that hill.
3. A climb from every peak of a grid over all parameter values that is nearly as high. None is left
   out for lying close to the answer so far: two hills can be closer together than the grid. From a
   peak on a limit, one climb also keeps to that limit first. See `refine`.
4. A check, in four parts. See `check`.
5. If the check fails, one retry with a different method, and the check again.
6. If that fails too, the fit has failed. It is never used.
"""

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
import scipy
import statsmodels
from scipy.optimize import minimize

from macrotelos.core.errors import CannotForecastError
from macrotelos.econometrics.likelihoods import Positions
from macrotelos.econometrics.search import Box, Floats, Function, best_step, climb

# Recorded with every forecast, because a new version may change the last digits of an estimate.
SOFTWARE = (
    f"statsmodels {statsmodels.__version__}, scipy {scipy.__version__}, numpy {np.__version__}"
)

TOLERANCE = 1e-7  # of log-likelihood that a converged fit may still be short
MARGIN = 2.0  # hills up to this much lower on the grid are climbed too
AT_LIMIT = 1e-6  # distance from a limit
WEAK_CURVATURE = 1.0  # below this, the figures cannot say what a parameter is
LIBRARY_STEPS = 500
RETRY_STEPS = 2000
LEAST_SPREAD = 1e-8  # figures that vary less than this, in target units, are constant


class NotConvergedError(CannotForecastError):
    """The estimate failed the check, even after the retry."""

    def __init__(self) -> None:
        super().__init__("estimation did not converge after the declared retry")


class Problem(Protocol):
    """One model and one series. The parameters are searched inside `box`."""

    @property
    def box(self) -> Box: ...

    def log_likelihood(self, x: Floats) -> float:
        """Return the log-likelihood according to the library."""
        ...

    def library_answer(self) -> Floats:
        """Return the library's own estimate, which may be poor."""
        ...


@dataclass(frozen=True)
class Grid:
    """Parameter values that cover the whole of what is allowed, limits included.

    With `try_limits`, the best point on each limit counts as a hill of its own.
    """

    axes: tuple[Floats, ...]
    try_limits: bool = False
    nodes: Floats = field(init=False)  # one row for each point of the grid
    places: Positions = field(init=False)  # the same points, as positions along each axis

    def __post_init__(self) -> None:
        mesh = np.meshgrid(*self.axes, indexing="ij")
        object.__setattr__(self, "nodes", np.stack([m.ravel() for m in mesh], axis=1))
        places = np.indices(self.shape).reshape(len(self.axes), -1).T
        object.__setattr__(self, "places", places.astype(np.int64))

    @property
    def shape(self) -> tuple[int, ...]:
        return tuple(len(axis) for axis in self.axes)

    def peaks(self, values: Floats) -> list[int]:
        """Return every point at least as high as all its neighbours, and the best on each limit."""
        shaped = values.reshape(self.shape)
        padded = np.pad(shaped, 1, constant_values=-np.inf)
        top = np.isfinite(shaped)
        for shift in itertools.product((-1, 0, 1), repeat=len(self.axes)):
            window = tuple(slice(1 + s, 1 + s + n) for s, n in zip(shift, self.shape, strict=True))
            top &= shaped >= padded[window]
        found = set(np.flatnonzero(top.ravel()).tolist())
        if self.try_limits:
            for k, n in enumerate(self.shape):
                for edge in (0, n - 1):
                    on_limit = np.flatnonzero(self.places[:, k] == edge)
                    found.add(int(on_limit[np.argmax(values[on_limit])]))
        return sorted(found, key=lambda node: (-values[node], node))


@dataclass(frozen=True)
class Surface:
    """Our own log-likelihood at every grid point, for one sample.

    `start` turns a grid point into a full set of parameters.
    """

    grid: Grid
    values: Floats
    start: Callable[[int], Floats]

    def __post_init__(self) -> None:
        clean = np.where(np.isfinite(self.values), self.values, -np.inf)
        object.__setattr__(self, "values", clean)

    def worth_climbing(self, height: float) -> list[int]:
        """Return the peaks within `MARGIN` of the highest value known, highest first."""
        floor = max(height, float(self.values.max())) - MARGIN
        return [node for node in self.grid.peaks(self.values) if self.values[node] >= floor]


@dataclass(frozen=True)
class Estimate:
    """A converged estimate."""

    parameters: Floats
    log_likelihood: float
    at_limit: bool
    weakly_identified: bool
    library_shortfall: float  # log-likelihood missed by the library's own fit
    retried: bool


@dataclass(frozen=True)
class Fitted:
    """Parameters ready for forecasting, in the units of the figures, and how they were found.

    `search` is None for least squares, which has an exact answer and needs no search.
    """

    parameters: Floats
    search: Estimate | None = None


class Fits(Protocol):
    """One model on one series, fitted to any sample that starts with the first figure."""

    def fit(self, end: int) -> Fitted:
        """Estimate on the figures up to and including position `end`, and on nothing later."""
        ...

    def describe(self, parameters: Floats) -> dict[str, float]:
        """Name each parameter."""
        ...

    def forecasts(self, parameters: Floats, ends: Positions, steps: int) -> Floats:
        """Forecast the figures after each position in `ends`, with one row of parameters each."""
        ...


def check(problem: Problem, surface: Surface, x: Floats, climbed: set[int]) -> list[str]:
    """Look for any sign that `x` is not the best estimate. Returns the names of the failed tests.

    - finite: the parameters and the log-likelihood are finite numbers.
    - nearby: climbing from `x` gains at most `TOLERANCE`.
    - grid: no grid point is higher by more than `TOLERANCE`.
    - hills: a climb has started from every grid peak worth climbing. `climbed` holds those tried.
    """
    f = problem.log_likelihood
    height = f(x) if np.isfinite(x).all() else np.nan
    if not np.isfinite(height):
        return ["finite"]
    top = climb(f, x, problem.box)
    tests = {
        "nearby": top is not None and top[1] - height <= TOLERANCE,
        "grid": not (surface.values > height + TOLERANCE).any(),
        "hills": climbed.issuperset(surface.worth_climbing(height)),
    }
    return [name for name, passed in tests.items() if not passed]


class _Remembered:
    """A problem that never computes the same likelihood twice."""

    def __init__(self, problem: Problem) -> None:
        self._problem = problem
        self._known: dict[bytes, float] = {}
        self.box = problem.box

    def log_likelihood(self, x: Floats) -> float:
        key = x.tobytes()
        if key not in self._known:
            self._known[key] = self._problem.log_likelihood(x)
        return self._known[key]

    def library_answer(self) -> Floats:
        return self._problem.library_answer()


def estimate(problem: Problem, surface: Surface) -> Estimate:
    """Run the declared procedure. Raises NotConvergedError if no answer passes the check."""
    problem = _Remembered(problem)
    f, box = problem.log_likelihood, problem.box
    library = problem.library_answer()
    first = f(box.clip(library)) if np.isfinite(library).all() else -np.inf
    begin = box.clip(library)
    if not np.isfinite(first):
        first, begin = -np.inf, surface.start(int(np.argmax(surface.values)))
    x, height = climb(f, begin, box) or (begin, -np.inf)
    climbed = set()
    for node in surface.worth_climbing(height):
        top = refine(f, surface.start(node), box)
        if top is not None:
            climbed.add(node)
            if top[1] > height + TOLERANCE:
                x, height = top
    retried = bool(check(problem, surface, x, climbed))
    if retried:
        x = _retry(f, x, box)
        if check(problem, surface, x, climbed):
            raise NotConvergedError
        height = f(x)
    return Estimate(
        parameters=x,
        log_likelihood=height,
        at_limit=bool(((x - box.lower < AT_LIMIT) | (box.upper - x < AT_LIMIT)).any()),
        weakly_identified=weakest_curvature(f, x, box) < WEAK_CURVATURE,
        library_shortfall=max(height - first, 0.0),
        retried=retried,
    )


def refine(f: Function, start: Floats, box: Box) -> tuple[Floats, float] | None:
    """Climb from one peak of the grid, and return the highest top reached.

    The best answer can lie on a limit with a slight dip beside it. A free climb from another point
    of that limit may walk off it, and never see that answer. So for each limit that `start` is on,
    climb along the limit first, and then freely from there.
    """
    starts = [start]
    for i in np.flatnonzero((start == box.lower) | (start == box.upper)):
        lower, upper = box.lower.copy(), box.upper.copy()
        lower[i] = upper[i] = start[i]
        along = climb(f, start, Box(lower, upper))
        if along is not None:
            starts.append(along[0])
    tops = [top for s in starts if (top := climb(f, s, box)) is not None]
    return max(tops, key=lambda top: top[1], default=None)


def _retry(f: Function, x: Floats, box: Box) -> Floats:
    """Search again from the best point so far, with a method that uses no slopes, then climb."""

    def depth(z: Floats) -> float:
        value = f(box.clip(z))
        return -value if np.isfinite(value) else np.inf

    options = {"maxiter": RETRY_STEPS, "xatol": 1e-8, "fatol": 1e-10}
    found = box.clip(np.asarray(minimize(depth, x, method="Nelder-Mead", options=options).x))
    top = climb(f, found, box)
    return x if top is None or top[1] < f(x) else top[0]


def weakest_curvature(f: Function, x: Floats, box: Box) -> float:
    """Return how sharply the log-likelihood falls in its flattest direction.

    Parameters at a limit are left out. If all are, the answer is infinite.
    """
    free = np.flatnonzero((x - box.lower >= AT_LIMIT) & (box.upper - x >= AT_LIMIT))
    step = best_step(f, x, f(x), box, reach=AT_LIMIT)
    if not len(free) or step is None:
        return np.inf
    return float(np.linalg.eigvalsh(-step.curvature[np.ix_(free, free)])[0])
