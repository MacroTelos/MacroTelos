"""The plain, dated figures a model receives, and the units its forecasts are in.

A model gets a `Sample` and a number of steps. Nothing else. A `Sample` holds numbers and the date
of the first one, so a model has no object through which it could ask for later data.
"""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pandas as pd

from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Measure

Floats = npt.NDArray[np.float64]

CHANGE_OVER: dict[Measure, int] = {"level": 1, "index": 12, "rate": 0}
UNITS: dict[Measure, str] = {
    "level": "quarterly change, 100 x log",
    "index": "12-month change, 100 x log",
    "rate": "percent",
}


@dataclass(frozen=True, eq=False)
class Sample:
    """Figures as published, one for every period. NaN marks one that was never collected.

    `measure` says what the figures are *before* any change is taken: an index, a level or a rate.
    """

    measure: Measure
    first: pd.Period
    figures: Floats

    def __post_init__(self) -> None:
        # A copy with no link back to the array it came from, which may hold more than the model
        # should see.
        figures = np.array(self.figures, dtype=np.float64, copy=True)
        if figures.ndim != 1 or not len(figures) or np.isnan(figures[[0, -1]]).any():
            raise ValueError("a sample must begin and end with a published figure")
        if np.isinf(figures).any():
            raise ValueError("a sample cannot hold infinite figures")
        if self.measure != "rate" and (figures <= 0).any():
            raise ValueError("an index or level must be above zero. Are these growth rates?")
        figures.setflags(write=False)
        object.__setattr__(self, "figures", figures)

    def __len__(self) -> int:
        return len(self.figures)

    @property
    def last(self) -> pd.Period:
        return self.first + (len(self) - 1)


def lagged(x: Floats, by: int) -> Floats:
    """Shift figures so that position `i` holds the one from `by` periods earlier."""
    if by < 0:
        raise ValueError("a negative lag would read the future")
    out = np.full(len(x), np.nan)
    if by < len(x):
        out[by:] = x[: len(x) - by]
    return out


def in_target_units(sample: Sample) -> Floats:
    """Turn published figures into what is forecast and scored.

    Output becomes its quarterly change and prices their 12-month change, both as 100 times the
    difference in logs. Rates stay as they are. Where a figure needed for a change was never
    collected, the result is NaN. Forecasts and outcomes both pass through this one function.
    """
    if sample.measure == "rate":
        return np.array(sample.figures)
    logs = np.log(sample.figures)
    return np.asarray(100 * (logs - lagged(logs, CHANGE_OVER[sample.measure])), dtype=np.float64)


def bridged(sample: Sample) -> Sample:
    """Fill a single uncollected period with the midpoint of its neighbours, in logs for prices.

    Only for use as a model's *input* at the origin. The result is never an outcome, and never
    counts as a past error.
    """
    gaps = np.flatnonzero(np.isnan(sample.figures))
    if not len(gaps):
        return sample
    if (np.diff(gaps) == 1).any():
        raise CannotForecastError("two neighbouring periods were never collected")
    figures = np.array(sample.figures)
    before, after = figures[gaps - 1], figures[gaps + 1]
    midpoint = (before + after) / 2 if sample.measure == "rate" else np.sqrt(before * after)
    figures[gaps] = midpoint
    return Sample(sample.measure, sample.first, figures)
