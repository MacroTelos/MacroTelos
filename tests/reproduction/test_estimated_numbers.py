"""The models that estimate must also give the same forecasts on every computer.

They pass through an optimiser, so this is harder than for the benchmarks. The series are short,
because each model estimates again at every past date. The expected file was written on an
Apple-chip Mac. Print the largest difference on this computer with:

    uv run python -m tests.reproduction.test_estimated_numbers

The limit is the one for the benchmarks: 5e-7. After a deliberate change of method, raise the
method's version and write the file again with `--write`.
"""

import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.periods import Measure
from macrotelos.econometrics.estimation import Problem, estimate
from macrotelos.econometrics.search import Box, Floats
from macrotelos.forecasting.estimated import ESTIMATED
from macrotelos.forecasting.models import Prediction, predict_each
from tests.reproduction.test_forecast_numbers import TOLERANCE
from validation.judge import FITS, problem_for
from validation.series import Kind, published, recipes

EXPECTED = Path(__file__).with_name("expected_estimated.csv")
LENGTHS: dict[Measure, int] = {"level": 95, "index": 128, "rate": 118}
STEPS = [1, 3, 12, 14]
KEY = ["target", "model", "version", "series", "step"]
EXACT = ["df", "errors_used", "refits", "refits_failed", "at_limit", "weakly_identified"]
NUMBERS = ["centre", "scale", "lower_95", "upper_95"]


def produce(series: int) -> pd.DataFrame:
    rows = []
    for measure, models in ESTIMATED.items():
        for model in models:
            found = predict_each(model, published(measure, LENGTHS[measure], series), STEPS)
            for step, made in found.items():
                assert isinstance(made, Prediction)
                assert made.notes is not None
                low, high = made.distribution.interval(95)
                own = made.notes.own
                rows.append(
                    {
                        "target": measure,
                        "model": model.name,
                        "version": model.version,
                        "series": series,
                        "step": step,
                        "df": made.distribution.df,
                        "errors_used": made.errors_used,
                        "refits": made.notes.refits,
                        "refits_failed": len(made.notes.refits_failed),
                        "at_limit": str(own.at_limit),
                        "weakly_identified": str(own.weakly_identified),
                        "centre": made.distribution.centre,
                        "scale": made.distribution.scale,
                        "lower_95": low,
                        "upper_95": high,
                        "parameters": json.dumps(own.parameters),
                    }
                )
    return pd.DataFrame(rows).sort_values(KEY, ignore_index=True)


def differences(actual: pd.DataFrame) -> tuple[list[str], float]:
    """Columns that should match exactly but do not, and the largest difference in any number."""
    expected = pd.read_csv(EXPECTED, dtype={"version": str, "at_limit": str}, keep_default_na=False)
    expected = expected[expected["series"].isin(actual["series"])].reset_index(drop=True)
    if len(actual) != len(expected):
        return ["number of rows"], float("inf")
    expected["weakly_identified"] = expected["weakly_identified"].astype(str)
    wrong = [c for c in KEY + EXACT if actual[c].tolist() != expected[c].tolist()]
    largest = float((actual[NUMBERS] - expected[NUMBERS]).abs().max().max())
    for one, other in zip(actual["parameters"], expected["parameters"], strict=True):
        ours, theirs = json.loads(one), json.loads(other)
        if ours.keys() != theirs.keys():
            return [*wrong, "parameters"], float("inf")
        largest = max([largest, *(abs(ours[name] - theirs[name]) for name in ours)])
    return wrong, largest


@pytest.mark.parametrize("series", [1, 2])
def test_forecasts_match_the_reference_file(series: int) -> None:
    actual = produce(series)
    assert len(actual) == 6 * len(STEPS)
    wrong, largest = differences(actual)
    assert wrong == []
    assert largest < TOLERANCE


class Nudged:
    """The same problem, as another computer might see it."""

    def __init__(self, problem: Problem, seed: int) -> None:
        self._problem, self._random = problem, np.random.default_rng(seed)

    @property
    def box(self) -> Box:
        return self._problem.box

    def log_likelihood(self, x: Floats) -> float:
        return self._problem.log_likelihood(x) + 1e-12 * float(self._random.standard_normal())

    def library_answer(self) -> Floats:
        answer = self._problem.library_answer()
        return answer + 1e-3 * self._random.standard_normal(len(answer))


@pytest.mark.parametrize(("kind", "length"), [("airline", 110), ("arma", 95), ("damped", 106)])
def test_a_slightly_different_library_answer_changes_nothing_that_matters(
    kind: Kind, length: int
) -> None:
    """Rounding, and so the library's search, differs between computers. The estimate must not."""
    for i, recipe in enumerate(recipes(kind, length, 20, seed=504)):
        x = recipe.make()
        problem, surface = problem_for(kind, x), FITS[kind](x).surface(length - 1)
        here = estimate(problem, surface)
        there = estimate(Nudged(problem, i), surface)
        assert there.parameters == pytest.approx(here.parameters, abs=TOLERANCE)


if __name__ == "__main__":  # pragma: no cover
    table = pd.concat([produce(1), produce(2)]).sort_values(KEY, ignore_index=True)
    if sys.argv[1:] == ["--write"]:
        table.to_csv(EXPECTED, index=False)
        sys.exit()
    wrong, largest = differences(table)
    print(f"Computer: {platform.system()} {platform.machine()}, Python {platform.python_version()}")
    print(f"Forecasts compared, from models that estimate: {len(table)}")
    print(f"Columns that must match exactly but do not: {', '.join(wrong) or 'none'}")
    print(f"Largest difference in any number: {largest:.3g} (allowed: {TOLERANCE:g})")
    sys.exit(1 if wrong or not largest < TOLERANCE else 0)
