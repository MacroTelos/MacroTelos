"""The climb and the check on it, on simple functions whose highest point is known."""

import numpy as np
import pytest

from macrotelos.econometrics.search import Box, Floats, best_step, climb

SQUARE = Box(np.array([-1.0, -1.0]), np.array([1.0, 1.0]))


def bowl(top: tuple[float, float]) -> "Bowl":
    return Bowl(np.array(top))


class Bowl:
    """An upside-down bowl with its top at a known place, which may be outside the box."""

    def __init__(self, top: Floats) -> None:
        self.top = top

    def __call__(self, x: Floats) -> float:
        a, b = x - self.top
        return float(-3 * a * a - a * b - 2 * b * b)


def test_a_climb_reaches_the_top_or_the_right_limit() -> None:
    inside = climb(bowl((0.3, -0.7)), np.zeros(2), SQUARE)
    assert inside is not None
    assert inside[0] == pytest.approx([0.3, -0.7], abs=1e-9)
    # With the top at b = 2, the best point allowed is b = 1 and a = 0.3 - (1 - 2) / 6.
    edge = climb(bowl((0.3, 2.0)), np.zeros(2), SQUARE)
    assert edge is not None
    assert edge[0] == pytest.approx([0.3 + 1 / 6, 1.0], abs=1e-9)


def test_a_climb_leaves_a_saddle_and_a_ridge() -> None:
    """The slope is zero at both, so a check on the slope alone would stop there."""
    saddle = climb(lambda x: float(x[0] ** 2 - x[1] ** 2), np.zeros(2), SQUARE)
    assert saddle is not None
    assert abs(saddle[0][0]) == 1.0
    flat = climb(lambda x: float(-((x[0] - 0.2) ** 2)), np.array([0.9, 0.4]), SQUARE)
    assert flat is not None
    assert flat[0] == pytest.approx([0.2, 0.4], abs=1e-9)


def test_a_curved_ridge_is_followed_to_its_end() -> None:
    def ridge(x: Floats) -> float:
        return float(-((x[0] - 0.5) ** 2) - 50 * (x[1] - x[0] ** 2) ** 2)

    top = climb(ridge, np.array([-0.9, 0.9]), SQUARE)
    assert top is not None
    assert top[0] == pytest.approx([0.5, 0.25], abs=1e-5)
    assert -1e-10 < top[1] <= 0


def test_what_cannot_be_measured_is_never_called_the_top() -> None:
    def broken(x: Floats) -> float:
        return float("nan") if x[0] > 0 else 0.0

    assert climb(broken, np.array([0.5, 0.0]), SQUARE) is None
    assert climb(broken, np.zeros(2), SQUARE) is None
    assert best_step(broken, np.zeros(2), 0.0, SQUARE, 0.05) is None
