"""The declared fitting procedure, and the check that catches a fit which failed without saying so.

A library warned in only one of the 226 poor fits seen while this was designed. So these tests plant
failures that give no warning. The full validation run repeats them on 100 series for each model.
"""

from collections.abc import Callable

import numpy as np
import pytest

from macrotelos.econometrics import estimation
from macrotelos.econometrics.estimation import (
    Estimate,
    Grid,
    NotConvergedError,
    Problem,
    Surface,
    check,
    estimate,
)
from macrotelos.econometrics.search import Box, Floats
from validation.close import variant
from validation.judge import FITS, compare
from validation.planted import plant
from validation.series import Kind, recipes

KINDS: tuple[Kind, ...] = ("airline", "arma", "damped")
LENGTHS: dict[Kind, int] = {"airline": 110, "arma": 176, "damped": 138}


@pytest.mark.parametrize("kind", KINDS)
def test_a_converged_fit_meets_every_requirement(kind: Kind) -> None:
    for recipe in recipes(kind, LENGTHS[kind], 10, seed=501):
        x = recipe.make()
        verdict = compare(recipe, x, FITS[kind](x).fit(len(x) - 1))
        assert verdict.faults == (), verdict


@pytest.mark.parametrize("kind", KINDS)
def test_every_planted_silent_failure_is_caught_and_put_right(kind: Kind) -> None:
    trials = [trial for r in recipes(kind, LENGTHS[kind], 10, seed=502) for trial in plant(r)]
    wrong = [t for t in trials if t.short > 1e-6]
    assert len(wrong) >= 30
    assert [t for t in wrong if not t.caught_by] == []
    assert [t for t in wrong if t.short_after > 1e-6] == []
    right = [t for t in trials if t.kind == "nothing planted"]
    assert len(right) == 10
    assert not any(t.caught_by for t in right)


# The procedure itself, on a made-up likelihood with a low hill and a high one

AXIS = np.linspace(-1, 1, 21)
GRID = Grid((AXIS, AXIS))


def two_hills(x: Floats) -> float:
    low = 9 - 40 * ((x[0] + 0.6) ** 2 + (x[1] + 0.6) ** 2)
    high = 10 - 40 * ((x[0] - 0.53) ** 2 + (x[1] - 0.57) ** 2)
    return float(np.logaddexp(low, high))


class Made:
    """A made-up problem whose library gives whatever answer it is told to."""

    box = Box(np.array([-1.0, -1.0]), np.array([1.0, 1.0]))

    def __init__(self, answer: list[float], f: Callable[[Floats], float] = two_hills) -> None:
        self.answer, self.f, self.calls = np.array(answer), f, 0

    def log_likelihood(self, x: Floats) -> float:
        self.calls += 1
        return self.f(x)

    def library_answer(self) -> Floats:
        return self.answer

    def surface(self) -> Surface:
        values = np.array([self.f(node) for node in GRID.nodes])
        return Surface(GRID, values, lambda node: np.array(GRID.nodes[node]))


def test_a_lower_hill_is_left_for_the_higher_one() -> None:
    problem = Made([-0.6, -0.6])
    found = estimate(problem, problem.surface())
    assert found.parameters == pytest.approx([0.53, 0.57], abs=1e-6)
    assert found.library_shortfall == pytest.approx(1, abs=1e-3)
    assert not found.retried
    assert not found.at_limit
    assert not found.weakly_identified


@pytest.mark.parametrize("answer", [[np.nan, 0.0], [np.inf, 0.0]])
def test_a_library_with_no_answer_does_not_stop_the_search(answer: list[float]) -> None:
    problem = Made(answer)
    found = estimate(problem, problem.surface())
    assert found.parameters == pytest.approx([0.53, 0.57], abs=1e-6)
    assert found.library_shortfall == np.inf


def test_each_part_of_the_check_can_fail_alone() -> None:
    problem = Made([0.0, 0.0])
    surface, best = problem.surface(), np.array([0.53, 0.57])
    hills = set(GRID.peaks(surface.values))
    assert len(hills) == 2
    highest = max(hills, key=lambda node: surface.values[node])
    assert check(problem, surface, best, hills) == []
    assert check(problem, surface, np.array([np.nan, 0.0]), hills) == ["finite"]
    # Off the top by 0.0001, which costs 4e-7. No grid point is higher, so only a climb shows it.
    assert check(problem, surface, best + np.array([1e-4, 0]), hills) == ["nearby"]
    # A grid point that our own likelihood puts higher, while the library's sees nothing.
    raised = Surface(GRID, surface.values + 1, surface.start)
    assert check(problem, raised, best, hills) == ["grid"]
    assert check(problem, surface, best, {highest}) == ["hills"]


def test_the_retry_rescues_a_fit_and_is_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no climbing allowed, only the retry's own method can reach the top."""
    monkeypatch.setattr("macrotelos.econometrics.search.MOST_STEPS", 0)
    problem = Made([0.5, 0.5])
    # The check cannot see anything either without a climb, so give it the real one.
    real = estimation.check
    verdicts: list[list[str]] = []

    def checked(*given: object) -> list[str]:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr("macrotelos.econometrics.search.MOST_STEPS", 60)
            verdicts.append(real(*given))  # type: ignore[arg-type]
        return verdicts[-1]

    monkeypatch.setattr(estimation, "check", checked)
    found = estimate(problem, problem.surface())
    assert verdicts[0]
    assert verdicts[1] == []
    assert found.retried
    assert found.parameters == pytest.approx([0.53, 0.57], abs=1e-5)
    # Nothing in the retry is random: it gives the same digits every time.
    again = [estimate(problem, problem.surface()) for _ in range(3)]
    assert {a.parameters.tobytes() for a in again} == {found.parameters.tobytes()}


def test_a_fit_that_still_fails_is_never_used(monkeypatch: pytest.MonkeyPatch) -> None:
    tries = []

    def refuse(_p: Problem, _s: Surface, x: Floats, _e: object) -> list[str]:
        tries.append(x)
        return ["nearby"]

    monkeypatch.setattr(estimation, "check", refuse)
    problem = Made([0.0, 0.0])
    with pytest.raises(NotConvergedError, match="did not converge after the declared retry"):
        estimate(problem, problem.surface())
    assert len(tries) == 2


def test_labels_mark_limits_and_parameters_the_figures_cannot_set() -> None:
    def edge(x: Floats) -> float:
        return float(-20 * (x[0] - 1.2) ** 2 - 0.3 * x[1] ** 2)

    problem = Made([0.0, 0.5], edge)
    found: Estimate = estimate(problem, problem.surface())
    assert found.parameters == pytest.approx([1.0, 0.0], abs=1e-6)
    assert found.at_limit
    assert found.weakly_identified  # curvature 0.6, below 1


@pytest.mark.parametrize("number", [19, 84, 124])
def test_a_damped_trend_that_never_updates_is_weakly_identified(number: int) -> None:
    """With alpha at zero, the ratio of beta to alpha changes nothing, even at its own limit.

    These three series broke requirement R3 in the first full validation run.
    """
    recipe = recipes("damped", 60, 200, seed=3201)[number]
    x = recipe.make()
    fitted = FITS["damped"](x).fit(len(x) - 1)
    assert fitted.search is not None
    assert fitted.search.parameters[0] < 1e-6
    assert fitted.search.at_limit
    assert fitted.search.weakly_identified
    assert compare(recipe, x, fitted).faults == ()  # the likelihood and forecasts still agree


def test_a_share_at_its_limit_is_not_enough_for_the_label() -> None:
    x = recipes("damped", 412, 1, seed=3201)[0].make()  # alpha 1 and beta 0 made these figures
    found = FITS["damped"](x).fit(len(x) - 1).search
    assert found is not None
    assert found.parameters[0] > 0.5
    assert found.at_limit
    assert not found.weakly_identified


# Two hills side by side. An early version took a grid peak beside its answer for the same hill.


def judged(kind: Kind, x: Floats) -> Estimate:
    """Fit a series, and require everything that the reference requires."""
    fitted = FITS[kind](x).fit(len(x) - 1)
    assert fitted.search is not None
    assert compare(recipes(kind, len(x), 1, seed=0)[0], x, fitted).faults == ()
    return fitted.search


def test_the_series_that_showed_two_hills_side_by_side() -> None:
    """Hills at a share of 0 and of 0.0053. The early version stopped 0.00086 short."""
    found = judged("damped", variant(0, (0, 0))[1])
    assert found.parameters == pytest.approx([0.976790, 0, 0.98], abs=1e-5)


@pytest.mark.parametrize(
    ("size", "number"),
    [(0.01, 2), (0.01, 6), (0.01, 59), (0.03, 23), (0.03, 30), (0.03, 59), (0.1, 2), (0.1, 30)],
)
def test_series_like_it_with_two_hills_side_by_side(size: float, number: int) -> None:
    """Small changes to that series. The early version missed the higher hill in every one."""
    judged("damped", variant(size, (9104, number))[1])


@pytest.mark.parametrize(
    ("kind", "number", "figures"),
    [("damped", 25, 65), ("damped", 155, 77), ("arma", 89, 253), ("arma", 89, 261)],
)
def test_ordinary_series_with_two_hills_side_by_side(kind: Kind, number: int, figures: int) -> None:
    length = {"damped": 412, "arma": 266}[kind]
    judged(kind, recipes(kind, length, number + 1, seed=9106)[number].make()[:figures])


@pytest.mark.parametrize("apart", [0.16, 0.18, 0.2, 0.25])
@pytest.mark.parametrize("lower_by", [1e-5, 1e-3, 0.1])
def test_made_up_hills_side_by_side(apart: float, lower_by: float) -> None:
    """The library stands on the lower hill. Both are wide enough for the grid to show."""
    middle = np.array([apart, 0.0])

    def close(x: Floats) -> float:
        low = 5 - lower_by - 300 * float(x @ x)
        high = 5 - 300 * float((x - middle) @ (x - middle))
        return float(np.logaddexp(low, high))

    problem = Made([0.0, 0.0], close)
    found = estimate(problem, problem.surface())
    assert found.parameters == pytest.approx(middle, abs=0.005)
    assert found.log_likelihood >= close(middle)


def test_a_top_on_a_limit_with_a_dip_side_by_side() -> None:
    """Every free climb walks off the limit and stops 0.00012 short. One along the limit does not.

    The first correction, which only climbed from every peak, still missed this one.
    """
    found = judged("damped", variant(0.1, (9104, 24))[1])
    assert found.parameters == pytest.approx([0.965498, 0, 0.98], abs=1e-5)


def test_the_same_series_gives_the_same_estimate_to_the_last_digit() -> None:
    for kind in KINDS:
        x = recipes(kind, LENGTHS[kind], 3, seed=503)[2].make()
        first, second = (FITS[kind](np.array(x)).fit(len(x) - 1) for _ in range(2))
        assert first.parameters.tobytes() == second.parameters.tobytes()
