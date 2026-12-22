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
    curvature: Floats  # matrix of second derivatives


def best_step(f: Function, x: Floats, fx: float, box: Box, reach: float) -> Step | None:
    """Fit a quadratic to `f` around `x`, and find its highest point within reach and in the box.

    One rule covers a slope that is not zero, a flat direction, a saddle and a limit: every face,
    edge and corner of the region is tried. A parameter that makes no difference is left alone.
    Returns None if `f` cannot be measured around `x`.
    """
    k = len(x)
    e = np.eye(k) * SPACING
    up, down = np.array([f(x + d) for d in e]), np.array([f(x - d) for d in e])
    slope = (up - down) / (2 * SPACING)
    curve = np.diag((up - 2 * fx + down) / SPACING**2)
    for i, j in itertools.combinations(range(k), 2):
        corners = f(x + e[i] + e[j]) - f(x + e[i] - e[j]) - f(x - e[i] + e[j]) + f(x - e[i] - e[j])
        curve[i, j] = curve[j, i] = corners / (4 * SPACING**2)
    if not (np.isfinite(slope).all() and np.isfinite(curve).all()):
        return None
    low, high = np.maximum(box.lower - x, -reach), np.minimum(box.upper - x, reach)

    def promise(move: Floats) -> float:
        return float(slope @ move + move @ curve @ move / 2)

    best = Step(0.0, np.zeros(k), curve)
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
        if promise(move) > best.gain:
            best = Step(promise(move), move, curve)
    for i in range(k):
        shorter = np.where(np.arange(k) == i, 0.0, best.move)
        if promise(shorter) >= best.gain * (1 - NO_DIFFERENCE):
            best = Step(promise(shorter), shorter, curve)
    return best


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
        while step is not None:
            there = box.clip(x + step.move)
            value = f(there) if step.gain > 0 else fx
            if value > fx or step.gain <= SETTLED:
                break
            reach = min(reach, float(np.abs(step.move).max())) / 4
            if reach < NEAREST:
                return x, fx
            step = best_step(f, x, fx, box, reach)
        if step is None:
            return None
        if value > fx:
            x, fx = there, value
        if step.gain <= SETTLED:
            break
        if np.abs(step.move).max() > 0.9 * reach:
            reach = min(2 * reach, FARTHEST)
    return x, fx
