"""What every forecasting model must provide, and how its forecast gets an interval."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Measure
from macrotelos.forecasting.distributions import StudentT, fit_student_t
from macrotelos.forecasting.sample import CHANGE_OVER, Floats, Sample, bridged, in_target_units

# How many target figures a model sees before its first past error counts: 10 years of quarters or
# 5 years of months. All models for a target share this, so their intervals rest on the same dates.
FIGURES_BEFORE_ERRORS: dict[Measure, int] = {"level": 40, "index": 60, "rate": 60}
FEWEST_ERRORS = 40


class Model(Protocol):
    """A forecasting method. Change `version` whenever its numbers change."""

    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    @property
    def settings(self) -> Mapping[str, int]: ...

    def forecasts(self, sample: Sample, steps: int) -> Floats:
        """Forecast `steps` ahead from every date in the sample, in target units.

        Position `i` may use figures up to position `i` only. The last position is the forecast
        itself. The earlier ones show how wrong the method would have been before.
        """
        ...


@dataclass(frozen=True)
class Prediction:
    """A forecast with its distribution. `bridged` means an uncollected period was filled in."""

    distribution: StudentT
    errors_used: int
    bridged: bool


def past_errors(model: Model, sample: Sample, steps: int) -> Floats:
    """Return the errors the model would have made earlier within this same edition.

    Any forecast or outcome that needs an uncollected period is left out.
    """
    made = model.forecasts(sample, steps)
    start = CHANGE_OVER[sample.measure] + FIGURES_BEFORE_ERRORS[sample.measure] - 1
    errors = (in_target_units(sample)[steps:] - made[:-steps])[start:]
    return errors[~np.isnan(errors)]


def predict(model: Model, sample: Sample, steps: int) -> Prediction:
    """Forecast one target `steps` periods after the last published figure."""
    if steps < 1:
        raise ValueError("a forecast must look at least one step ahead")
    errors = past_errors(model, sample, steps)
    if len(errors) < FEWEST_ERRORS:
        raise CannotForecastError(
            f"only {len(errors)} past errors, and an interval needs at least {FEWEST_ERRORS}"
        )
    centre = float(model.forecasts(sample, steps)[-1])
    filled = bool(np.isnan(centre))
    if filled:
        centre = float(model.forecasts(bridged(sample), steps)[-1])
    return Prediction(fit_student_t(centre, errors), len(errors), filled)
