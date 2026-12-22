"""What every forecasting model must provide, and how its forecast gets an interval."""

from collections.abc import Mapping, Sequence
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


@dataclass(frozen=True)
class OwnFit:
    """The fit behind the forecast itself. None marks something that does not apply to the method.

    `at_limit` means a parameter sits on the edge of what is allowed. `weakly_identified` means the
    figures cannot say what one of the parameters is. `library_shortfall` is how much
    log-likelihood the library's own fit missed. It is infinite if that fit gave no usable answer.
    """

    software: str
    parameters: Mapping[str, float]
    at_limit: bool | None = None
    weakly_identified: bool | None = None
    library_shortfall: float | None = None
    retried: bool | None = None


@dataclass(frozen=True)
class PastFits:
    """What happened at each earlier position in the sample. Every entry is a position."""

    tried: tuple[int, ...] = ()
    retried: tuple[int, ...] = ()
    failed: tuple[int, ...] = ()
    carried: tuple[int, ...] = ()  # a fit failed, so parameters from an earlier fit were used
    unfitted: tuple[int, ...] = ()  # no fit had succeeded yet, so there is no past error


@dataclass(frozen=True)
class History:
    """A model's forecasts from every position in one edition, in target units.

    `values` has one row for each number of steps and one column for each position in the sample.
    A method with nothing to estimate leaves the other two empty.
    """

    values: Floats
    own: OwnFit | None = None
    past: PastFits | None = None


@dataclass(frozen=True)
class FitNotes:
    """The fits behind one forecast and its interval, with each date named by its newest figure.

    Only dates that gave this interval a past error are listed. A forecast further ahead has fewer.
    """

    own: OwnFit
    refits: int
    refits_retried: int
    refits_failed: tuple[str, ...]
    carried: tuple[str, ...]
    unfitted: tuple[str, ...]


class Model(Protocol):
    """A forecasting method. Change `version` whenever its numbers change."""

    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    @property
    def settings(self) -> Mapping[str, int | float | str]: ...

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        """Forecast each number of steps ahead, from every date in the sample.

        Position `i` may use figures up to position `i` only. The last position is the forecast
        itself. The earlier ones show how wrong the method would have been before.

        All steps come from one call, so a method that is slow to fit does it once for each date.
        Positions before `since` are not needed, and may be left as NaN to save time.

        Raises CannotForecastError if the forecast itself cannot be made.
        """
        ...


@dataclass(frozen=True)
class Prediction:
    """A forecast with its distribution. `bridged` means an uncollected period was filled in."""

    distribution: StudentT
    errors_used: int
    bridged: bool
    notes: FitNotes | None = None


def first_error_position(measure: Measure) -> int:
    """Return the earliest position in a sample whose forecast counts as a past error."""
    return CHANGE_OVER[measure] + FIGURES_BEFORE_ERRORS[measure] - 1


def past_errors(made: Floats, sample: Sample, steps: int) -> Floats:
    """Return the errors a model would have made earlier within this same edition.

    `made` is its forecast from every position, `steps` ahead. Any forecast or outcome that needs
    an uncollected period is left out.
    """
    errors = (in_target_units(sample)[steps:] - made[:-steps])[
        first_error_position(sample.measure) :
    ]
    return errors[~np.isnan(errors)]


def predict_each(
    model: Model, sample: Sample, steps: Sequence[int]
) -> dict[int, Prediction | CannotForecastError]:
    """Forecast one target several numbers of periods after the last published figure.

    Each number of steps gets its forecast, or the reason there is none. One may succeed where
    another fails: a longer step leaves fewer past errors.
    """
    if min(steps) < 1:
        raise ValueError("a forecast must look at least one step ahead")
    last = len(sample) - 1
    start = min(first_error_position(sample.measure), last)
    try:
        made = model.forecasts(sample, steps, since=start)
    except CannotForecastError as problem:
        return dict.fromkeys(steps, problem)
    filled: History | None = None
    found: dict[int, Prediction | CannotForecastError] = {}
    for row, ahead in enumerate(steps):
        try:
            errors = past_errors(made.values[row], sample, ahead)
            if len(errors) < FEWEST_ERRORS:
                raise CannotForecastError(
                    f"only {len(errors)} past errors, and an interval needs at least "
                    f"{FEWEST_ERRORS}"
                )
            centre, own = float(made.values[row, -1]), made.own
            gap = bool(np.isnan(centre))
            if gap:
                if filled is None:
                    filled = model.forecasts(bridged(sample), steps, since=last)
                centre, own = float(filled.values[row, -1]), filled.own
            notes = _notes(own, made.past, sample, ahead)
            found[ahead] = Prediction(fit_student_t(centre, errors), len(errors), gap, notes)
        except CannotForecastError as problem:
            found[ahead] = problem
    return found


def _notes(
    own: OwnFit | None, past: PastFits | None, sample: Sample, ahead: int
) -> FitNotes | None:
    if own is None:
        return None
    past = past or PastFits()
    newest = len(sample) - 1 - ahead  # the last position whose outcome is in the sample

    def dates(positions: Sequence[int]) -> tuple[str, ...]:
        return tuple(str(sample.first + p) for p in positions if p <= newest)

    return FitNotes(
        own=own,
        refits=len(dates(past.tried)),
        refits_retried=len(dates(past.retried)),
        refits_failed=dates(past.failed),
        carried=dates(past.carried),
        unfitted=dates(past.unfitted),
    )


def predict(model: Model, sample: Sample, steps: int) -> Prediction:
    """Forecast one target `steps` periods after the last published figure."""
    result = predict_each(model, sample, [steps])[steps]
    if isinstance(result, CannotForecastError):
        raise result
    return result
