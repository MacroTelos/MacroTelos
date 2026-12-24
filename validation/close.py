"""Judge the procedure where two hills of the likelihood lie close together.

Added after the validation was designed. An early version left out any grid peak next to its answer
so far, and took it for the same hill. A comparison outside the approved tests found one series
where the peak left out was the higher one. Two sources give such cases here: past dates of
ordinary series, and small changes to the series that was found.
"""

import itertools
from dataclasses import dataclass

import numpy as np

from macrotelos.econometrics.estimation import NotConvergedError, Problem, Surface
from macrotelos.econometrics.search import Floats, climb
from validation.coverage import Case, economy
from validation.judge import FITS, MOST_SHORT, Verdict, compare, problem_for
from validation.series import Recipe

SIDE_BY_SIDE = 2  # grid steps between two peaks, in every parameter
APART = (1e-3, 0.15)  # least and most distance between two close tops, in the farthest parameter
# The series on which the fault was found: 194 months of one from the part `ways`, seed 3701.
FOUND = (Case("damped_trend", "rate", 500, 7), 3701, 5)
FOUND_FIGURES = 194


@dataclass(frozen=True)
class CloseCase:
    """One sample with two tops close together, and the reference's verdict on the package's fit."""

    figures: int
    second_top_lower_by: float
    verdict: Verdict


def side_by_side(surface: Surface) -> list[int]:
    """Return every peak worth climbing, if at least two of them are side by side."""
    nodes = surface.worth_climbing(-np.inf)
    places = [surface.grid.places[node] for node in nodes]
    pairs = itertools.combinations(places, 2)
    return nodes if any((np.abs(a - b) <= SIDE_BY_SIDE).all() for a, b in pairs) else []


def second_top(problem: Problem, surface: Surface) -> float | None:
    """Climb from peaks that are side by side. Return how much lower the second of two tops is.

    Returns None unless there is a second top close by. Two points of equal height do not count:
    they lie on one flat ridge, where the figures cannot say what a parameter is.
    """
    starts = [surface.start(node) for node in side_by_side(surface)]
    tops = [top for s in starts if (top := climb(problem.log_likelihood, s, problem.box))]
    if not tops:
        return None
    best, height = max(tops, key=lambda top: top[1])
    near = [
        height - other
        for x, other in tops
        if APART[0] < np.abs(x - best).max() < APART[1] and height - other > MOST_SHORT
    ]
    return min(near, default=None)


def _judge(recipe: Recipe, known: Floats, lower: float) -> CloseCase:
    try:
        verdict = compare(recipe, known, FITS[recipe.kind](known).fit(len(known) - 1))
    except NotConvergedError:
        verdict = Verdict(recipe, converged=False)
    return CloseCase(len(known), lower, verdict)


def natural(recipe: Recipe, first: int, every: int, most: int) -> tuple[int, list[CloseCase]]:
    """Look for close tops at past dates of one series, and judge up to `most` of them.

    `first` is the smallest number of figures. Returns the number of dates looked at, and the cases.
    """
    x = recipe.make()
    history, looked = FITS[recipe.kind](x), 0
    cases: list[CloseCase] = []
    for n in range(first, len(x) + 1, every):
        if len(cases) == most:
            break
        looked += 1
        lower = second_top(problem_for(recipe.kind, x[:n]), history.surface(n - 1))
        if lower is not None:
            cases.append(_judge(recipe, x[:n], lower))
    return looked, cases


def variant(size: float, seed: tuple[int, int]) -> tuple[Recipe, Floats]:
    """Add noise to the series that was found, `size` times as large as its monthly changes."""
    setting, whole = economy(*FOUND)
    x = np.asarray(whole.figures[:FOUND_FIGURES])
    noise = np.random.default_rng(seed).standard_normal(len(x)) * float(np.diff(x).std())
    return Recipe("damped", setting, "normal", len(x), seed), x + size * noise


def varied(size: float, seed: tuple[int, int]) -> CloseCase:
    """Judge one variant, whether or not it still has two tops. If not, the gap is 0."""
    recipe, x = variant(size, seed)
    lower = second_top(problem_for("damped", x), FITS["damped"](x).surface(len(x) - 1))
    return _judge(recipe, x, lower or 0.0)
