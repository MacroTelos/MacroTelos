"""On artificial data, where the truth is known, intervals must hold as often as they claim.

Each benchmark is run on an economy in which it is the right method, 6,000 times. Every run has 500
figures. With much shorter samples and long horizons the intervals are too narrow. The size of that
is measured in docs/VALIDATION.md, and cannot be tested away.
"""

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.periods import Measure
from macrotelos.forecasting.benchmarks import BaseEffect, HistoricalMean, NoChange, RollingMean
from macrotelos.forecasting.models import Model, predict
from macrotelos.forecasting.sample import Floats, Sample, in_target_units

DRAWS = 6_000
LENGTH = 500
Shocks = Callable[[int], Floats]


def steady_growth(shocks: Shocks, length: int) -> Floats:
    return np.exp(np.cumsum(0.005 + 0.006 * shocks(length)))


def drifting_growth(shocks: Shocks, length: int) -> Floats:
    return np.exp(np.cumsum(np.cumsum(0.0005 * shocks(length))))


def seasonal_prices(shocks: Shocks, length: int) -> Floats:
    season = 0.002 * np.sin(2 * np.pi * np.arange(length) / 12)
    return np.exp(np.cumsum(0.002 + season + 0.003 * shocks(length)))


def drifting_inflation(shocks: Shocks, length: int) -> Floats:
    inflation = 0.02 + np.cumsum(0.002 * shocks(length))
    logs = np.zeros(length)
    for month in range(12):
        logs[month::12] = np.cumsum(inflation[month::12])
    return np.exp(logs)


def drifting_rate(shocks: Shocks, length: int) -> Floats:
    return 50 + np.cumsum(0.15 * shocks(length))


# Steps are those needed at the main horizon: one quarter, or three months, plus the usual delay.
CASES: list[tuple[Measure, Model, Callable[[Shocks, int], Floats], int]] = [
    ("level", RollingMean(), steady_growth, 2),
    ("level", HistoricalMean(), steady_growth, 2),
    ("level", NoChange(), drifting_growth, 2),
    ("index", BaseEffect(), seasonal_prices, 5),
    ("index", NoChange(), drifting_inflation, 5),
    ("rate", NoChange(), drifting_rate, 7),
]


@pytest.mark.parametrize(
    ("measure", "model", "economy", "steps"), CASES, ids=[f"{c[0]}-{c[1].name}" for c in CASES]
)
def test_intervals_hold_what_they_claim(
    measure: Measure, model: Model, economy: Callable[[Shocks, int], Floats], steps: int
) -> None:
    random = np.random.default_rng([20261220, steps])
    first = pd.Period("1960Q1", "Q") if measure == "level" else pd.Period("1960-01", "M")
    inside = {80: 0, 95: 0}
    for _ in range(DRAWS):
        figures = economy(random.standard_normal, LENGTH + steps)
        truth = in_target_units(Sample(measure, first, figures))[-1]
        distribution = predict(model, Sample(measure, first, figures[:LENGTH]), steps).distribution
        for level in inside:
            low, high = distribution.interval(level)
            inside[level] += bool(low <= truth <= high)
    assert 78 <= 100 * inside[80] / DRAWS <= 82
    assert 94 <= 100 * inside[95] / DRAWS <= 96
