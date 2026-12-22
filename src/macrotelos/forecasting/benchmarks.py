"""Simple methods that any serious model has to beat.

The first one listed for each kind of target is its main benchmark. It was chosen by argument,
before any accuracy was measured, so it cannot have been picked to flatter another model.

Two familiar methods are left out because they are these ones under another name. For output, a
random walk with drift in the level is the historical mean of growth. For prices, repeating each
monthly change from a year ago gives no change in the 12-month rate.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from macrotelos.core.periods import Measure
from macrotelos.forecasting.models import History, Model
from macrotelos.forecasting.sample import Floats, Sample, in_target_units, lagged


def _needs(sample: Sample, measure: Measure) -> Floats:
    if sample.measure != measure:
        raise ValueError(f"this method needs figures of type {measure!r}, not {sample.measure!r}")
    return np.asarray(np.log(sample.figures), dtype=np.float64)


def _same_at_every_step(made: Floats, steps: Sequence[int]) -> History:
    return History(np.tile(made, (len(steps), 1)))


@dataclass(frozen=True)
class NoChange:
    """The latest published value, at every horizon."""

    name: str = "no_change"
    version: str = "1"

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return {}

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        return _same_at_every_step(in_target_units(sample), steps)


@dataclass(frozen=True)
class HistoricalMean:
    """Average quarterly growth since the sample began."""

    name: str = "historical_mean"
    version: str = "1"

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return {}

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        logs = _needs(sample, "level")
        # Quarterly changes add up to the total change, so their average needs only the two ends.
        quarters = np.arange(len(logs), dtype=np.float64)
        quarters[0] = np.nan
        return _same_at_every_step(100 * (logs - logs[0]) / quarters, steps)


@dataclass(frozen=True)
class RollingMean:
    """Average quarterly growth over the latest quarters."""

    quarters: int = 40
    name: str = "rolling_mean"
    version: str = "1"

    def __post_init__(self) -> None:
        if self.quarters < 1:
            raise ValueError("a rolling mean needs at least one quarter")

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return {"quarters": self.quarters}

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        logs = _needs(sample, "level")
        change = logs - lagged(logs, self.quarters)
        return _same_at_every_step(100 * change / self.quarters, steps)


@dataclass(frozen=True)
class BaseEffect:
    """Known months as published, and unknown ones at their average for that calendar month.

    Most of a 12-month rate a few months ahead has already happened. This uses the published months
    as they are, and sets each coming month to its average change over the latest `years` years.
    """

    years: int = 5
    name: str = "base_effect"
    version: str = "1"

    def __post_init__(self) -> None:
        if self.years < 1:
            raise ValueError("a calendar-month average needs at least one year")

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return {"years": self.years}

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        logs = _needs(sample, "index")
        monthly = logs - lagged(logs, 1)
        usual = np.mean([lagged(monthly, 12 * y) for y in range(self.years)], axis=0)
        return History(np.stack([self._ahead(logs, usual, step) for step in steps]))

    def _ahead(self, logs: Floats, usual: Floats, steps: int) -> Floats:
        known = logs - lagged(logs, 12 - steps) if steps < 12 else np.zeros(len(logs))
        total = np.array(known)
        for ahead in range(max(1, steps - 11), steps + 1):
            # The latest month already published that shares the coming month's place in the year.
            total += lagged(usual, (-ahead) % 12)
        return np.asarray(100 * total, dtype=np.float64)


BENCHMARKS: dict[Measure, tuple[Model, ...]] = {
    "level": (RollingMean(), HistoricalMean(), NoChange()),
    "index": (BaseEffect(), NoChange()),
    "rate": (NoChange(),),
}
