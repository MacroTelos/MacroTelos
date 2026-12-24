"""Climb to the highest point of a smooth function inside a box, and tell whether one is near.

Every step is deterministic. Nothing here knows about models or data.
"""

import itertools
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

Floats = npt.NDArray[np.float64]
Function = Callable[[Floats], float]

SPACING = 2.5e-4  # between the points used to measure slope and curvature
REACH = 0.05  # how far one step may go at first, in each parameter
FARTHEST = 0.4
NEAREST = 1e-7  # steps shorter than this are not worth taking
SETTLED = 1e-10  # stop when a step promises less than this
LAST_REACH = 1e-4  # how far the very last step may go
MOST_STEPS = 60
NO_DIFFERENCE = 1e-6  # share of a step's promise that may be given up to leave a parameter alone


@dataclass(frozen=True)
class Box:
    """The values each parameter may take, limits included."""

    lower: Floats
    upper: Floats

    def clip(self, x: Floats) -> Floats:
        return np.clip(x, self.lower, self.upper)


@dataclass(frozen=True)
class Step:
    """The best move according to a quadratic fitted around a point."""

    gain: float
    move: Floats
    slope: Floats
    curvature: Floats  # matrix of second derivatives


def _slope(f: Function, x: Floats, spacing: float) -> Floats:
    e = np.eye(len(x)) * spacing
    return np.array([(f(x + d) - f(x - d)) / (2 * spacing) for d in e])


def _curvature(f: Function, x: Floats, fx: float) -> Floats:
    e = np.eye(len(x)) * SPACING
    curve = np.diag([(f(x + d) - 2 * fx + f(x - d)) / SPACING**2 for d in e])
    for i, j in itertools.combinations(range(len(x)), 2):
        corners = f(x + e[i] + e[j]) - f(x + e[i] - e[j]) - f(x - e[i] + e[j]) + f(x - e[i] - e[j])
        curve[i, j] = curve[j, i] = corners / (4 * SPACING**2)
    return curve


def best_step(f: Function, x: Floats, fx: float, box: Box, reach: float) -> Step | None:
    """Fit a quadratic to `f` around `x`, and find its highest point within reach and in the box.

    Returns None if `f` cannot be measured around `x`.
    """
    return _highest(_slope(f, x, SPACING), _curvature(f, x, fx), x, box, reach)


def _highest(slope: Floats, curve: Floats, x: Floats, box: Box, reach: float) -> Step | None:
    """One rule covers a slope that is not zero, a flat direction, a saddle and a limit.

    Every face, edge and corner of the region is tried. A parameter that makes no difference is
    left alone.
    """
    if not (np.isfinite(slope).all() and np.isfinite(curve).all()):
        return None
    k = len(x)
    low, high = np.maximum(box.lower - x, -reach), np.minimum(box.upper - x, reach)

    def promise(move: Floats) -> float:
        return float(slope @ move + move @ curve @ move / 2)

    best, gain = np.zeros(k), 0.0
    for face in itertools.product((None, 0, 1), repeat=k):
        move = np.array([0.0 if s is None else (low, high)[s][i] for i, s in enumerate(face)])
        free = [i for i, s in enumerate(face) if s is None]
        if free:
            try:
                move[free] = np.linalg.solve(
                    -curve[np.ix_(free, free)], slope[free] + curve[free] @ move
                )
            except np.linalg.LinAlgError:
                continue
            inside = (move >= low - 1e-15) & (move <= high + 1e-15)
            if not inside.all():  # also refuses anything that is not a number
                continue
        if promise(move) > gain:
            best, gain = move, promise(move)
    for i in range(k):
        shorter = np.where(np.arange(k) == i, 0.0, best)
        if promise(shorter) >= gain * (1 - NO_DIFFERENCE):
            best, gain = shorter, promise(shorter)
    return Step(gain, best, slope, curve)


def climb(f: Function, x: Floats, box: Box) -> tuple[Floats, float] | None:
    """Follow the best step uphill until none promises more than `SETTLED`.

    Each promised step is tried for real. If it does not go up, look four times closer. Returns the
    highest point reached and its value, or None if `f` cannot be measured there.
    """
    x = box.clip(x)
    fx, reach = f(x), REACH
    if not np.isfinite(fx):
        return None
    for _ in range(MOST_STEPS):
        step = best_step(f, x, fx, box, reach)
        while step is not None and step.gain > SETTLED:
            there = box.clip(x + step.move)
            value = f(there)
            if value > fx:
                break
            reach = min(reach, float(np.abs(step.move).max())) / 4
            if reach < NEAREST:
                return _settle(f, x, fx, step, box)
            step = best_step(f, x, fx, box, reach)
        if step is None:
            return None
        if step.gain <= SETTLED:
            return _settle(f, x, fx, step, box)
        x, fx = there, value
        if np.abs(step.move).max() > 0.9 * reach:
            reach = min(2 * reach, FARTHEST)
    return x, fx


def _settle(f: Function, x: Floats, fx: float, step: Step, box: Box) -> tuple[Floats, float]:
    """Take one last tiny step, from a more exact slope.

    The usual slope puts the top up to 1e-6 away from the true one. That costs almost nothing in
    height. But the place where a climb stopped would then depend on where it began, and so on the
    last digits of the library's answer, which differ between kinds of computer.
    """
    slope = (4 * _slope(f, x, SPACING / 2) - step.slope) / 3
    last = _highest(slope, step.curvature, x, box, LAST_REACH)
    if last is None:
        return x, fx
    there = box.clip(x + last.move)
    value = f(there)
    return (there, value) if value > fx - SETTLED else (x, fx)
