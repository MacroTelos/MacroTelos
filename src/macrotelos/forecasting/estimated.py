"""The models that estimate something: one simple reference model, and one more for each target.

- `ar_bic`, for every target: growth, monthly price changes or the rate, on its own recent past.
- `arma_11`, for output: quarterly growth around a mean.
- `airline`, for consumer prices: a seasonal model of 100 x log prices.
- `damped_trend`, for unemployment: a level, and a trend that fades.

Every model estimates its parameters again at each past date, from the figures up to that date. So a
past error is one that this method would really have made. Nothing is carried from one forecast date
to another, and no fit starts from the answer of another.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Frequency, Measure
from macrotelos.econometrics import airline, arma, damped_trend, estimation
from macrotelos.econometrics.autoregression import AutoregressionFits
from macrotelos.econometrics.estimation import Fits, Fitted, NotConvergedError
from macrotelos.econometrics.likelihoods import Positions
from macrotelos.forecasting.models import (
    History,
    Model,
    OwnFit,
    PastFits,
    first_error_position,
)
from macrotelos.forecasting.origins import HORIZONS
from macrotelos.forecasting.sample import CHANGE_OVER, UNITS, Floats, Sample

FREQUENCIES: dict[Measure, Frequency] = {"level": "Q", "index": "M", "rate": "M"}
MOST_LAGS: dict[Measure, int] = {"level": 4, "index": 13, "rate": 13}


@dataclass(frozen=True)
class Estimated(ABC):
    """A model fitted again every `refit_every` periods, counted back from the forecast date.

    In between, new figures update the model with its parameters unchanged. Real forecasts use 1,
    so that the past errors come from exactly the method that makes the forecast.
    """

    measure: Measure
    refit_every: int = 1

    def __post_init__(self) -> None:
        if self.refit_every < 1:
            raise ValueError("a model must be fitted every period, or less often")

    @property
    @abstractmethod
    def method(self) -> str:
        """Name the method, without the schedule."""

    @property
    def name(self) -> str:
        return self.method if self.refit_every == 1 else f"{self.method}_every_{self.refit_every}"

    @property
    def version(self) -> str:
        """Return 2 for every model that searches. Version 1 could miss a peak beside another."""
        return "2"

    @property
    def frequency(self) -> Frequency:
        return FREQUENCIES[self.measure]

    @property
    def unit(self) -> str:
        return UNITS[self.measure]

    @property
    def horizons(self) -> tuple[int, ...]:
        return HORIZONS[self.frequency]

    @property
    def settings(self) -> Mapping[str, int | float | str]:
        return {"refit_every": self.refit_every, **self.choices}

    @property
    def choices(self) -> Mapping[str, int | float | str]:
        """Return every fixed choice that affects this method's numbers."""
        return {
            "library_steps": estimation.LIBRARY_STEPS,
            "retry_steps": estimation.RETRY_STEPS,
            "tolerance": estimation.TOLERANCE,
            "margin": estimation.MARGIN,
        }

    @abstractmethod
    def _fits(self, figures: Floats) -> tuple[Fits, int]:
        """Prepare the modelled series. Also return how many figures come before its first one."""

    def _in_target_units(self, figures: Floats, ends: Positions, path: Floats) -> Floats:
        """Turn forecasts of the modelled series into forecasts of the target."""
        del figures, ends
        return path

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        """Forecast each number of steps ahead, from position `since` on. See `Model`.

        Positions after an uncollected period are left as NaN. They would need the missing figure.
        """
        if sample.measure != self.measure:
            raise ValueError(f"{self.name} is set up for {self.measure}, not {sample.measure}")
        last = len(sample) - 1
        if last < first_error_position(self.measure):
            raise CannotForecastError(f"{len(sample)} figures are too few to test this model on")
        gaps = np.flatnonzero(np.isnan(sample.figures))
        newest = int(gaps[0]) - 1 if len(gaps) else last
        figures = sample.figures[: newest + 1]
        fits, before = self._fits(figures)
        walk = _walk(fits, before, last, range(since, newest + 1), self.refit_every)
        values = np.full((len(steps), len(sample)), np.nan)
        if walk.parameters:
            ends = np.array(walk.ends)
            path = fits.forecasts(np.stack(walk.parameters), ends - before, max(steps))
            target = self._in_target_units(figures, ends, path)
            values[:, ends] = target[:, np.array(steps) - 1].T
        own = _own(fits, walk.own) if walk.own else None
        return History(values, own, walk.past)


@dataclass(frozen=True)
class _Walk:
    """The parameters in force at each position, and a record of every fit behind them."""

    ends: list[int]
    parameters: list[Floats]
    own: Fitted | None
    past: PastFits


def _walk(fits: Fits, before: int, last: int, wanted: range, every: int) -> _Walk:
    """Fit at every scheduled position, and note what is in force at each wanted one.

    A past fit that fails leaves the parameters from the latest fit that worked, and every position
    where that happens is recorded. If the fit at `last` fails, there is no forecast.
    """
    ends: list[int] = []
    parameters: list[Floats] = []
    tried, retried, failed, carried, unfitted = ([] for _ in range(5))
    current: Fitted | None = None
    stale = False
    back = -(-(last - wanted.start) // every) * every  # start at or before the first one wanted
    for position in range(max(last - back, 0), wanted.stop):
        if (last - position) % every == 0:
            again = False
            try:
                current = fits.fit(position - before)
                stale, again = False, current.search is not None and current.search.retried
            except CannotForecastError as problem:
                if position == last:
                    raise
                stale, again = True, isinstance(problem, NotConvergedError)
                failed.append(position)
            if position < last:
                tried.append(position)
                retried += [position] * again
        if position < wanted.start:
            continue
        if current is None:
            unfitted.append(position)
            continue
        if stale:
            carried.append(position)
        ends.append(position)
        parameters.append(current.parameters)
    past = PastFits(*(tuple(kept) for kept in (tried, retried, failed, carried, unfitted)))
    return _Walk(ends, parameters, current if wanted.stop > last else None, past)


def _own(fits: Fits, fitted: Fitted) -> OwnFit:
    parameters, search = fits.describe(fitted.parameters), fitted.search
    if search is None:
        return OwnFit(estimation.SOFTWARE, parameters)
    return OwnFit(
        software=estimation.SOFTWARE,
        parameters=parameters,
        at_limit=search.at_limit,
        weakly_identified=search.weakly_identified,
        library_shortfall=search.library_shortfall,
        retried=search.retried,
    )


def _prices(figures: Floats) -> Floats:
    return np.asarray(100 * np.log(figures))


def _twelve_month_change(figures: Floats, ends: Positions, path: Floats) -> Floats:
    """Subtract the price 12 months before each step. It may be known, or itself a forecast."""
    p, out = _prices(figures), np.empty(path.shape)
    over = CHANGE_OVER["index"]
    for step in range(1, path.shape[1] + 1):
        base = p[ends + step - over] if step <= over else path[:, step - over - 1]
        out[:, step - 1] = path[:, step - 1] - base
    return out


@dataclass(frozen=True)
class Autoregression(Estimated):
    """The next figure depends on the latest k, with k from 0 up, chosen by BIC at every fit.

    Prices are modelled as monthly changes, which are then added up. Modelling the 12-month change
    directly would give errors that overlap by 11 months.
    """

    @property
    def method(self) -> str:
        return "ar_bic"

    @property
    def version(self) -> str:
        return "1"

    @property
    def choices(self) -> Mapping[str, int | float | str]:
        return {"most_lags": MOST_LAGS[self.measure], "lag_chosen_by": "BIC"}

    def _fits(self, figures: Floats) -> tuple[Fits, int]:
        lags = MOST_LAGS[self.measure]
        if self.measure == "rate":
            return AutoregressionFits(figures, lags), 0
        return AutoregressionFits(np.diff(_prices(figures)), lags), 1

    def _in_target_units(self, figures: Floats, ends: Positions, path: Floats) -> Floats:
        if self.measure != "index":
            return path
        prices = _prices(figures)[ends][:, None] + np.cumsum(path, axis=1)
        return _twelve_month_change(figures, ends, prices)


@dataclass(frozen=True)
class Arma(Estimated):
    """ARMA(1,1): one shock can persist through `phi` and fade at once through `theta`."""

    measure: Measure = "level"

    @property
    def method(self) -> str:
        return "arma_11"

    @property
    def choices(self) -> Mapping[str, int | float | str]:
        return {**super().choices, "most_phi": arma.MOST_PHI}

    def _fits(self, figures: Floats) -> tuple[Fits, int]:
        return arma.ArmaFits(np.diff(_prices(figures))), 1


@dataclass(frozen=True)
class Airline(Estimated):
    """Seasonal ARIMA (0,1,1)(0,1,1)12: the trend and the seasonal pattern both drift slowly."""

    measure: Measure = "index"

    @property
    def method(self) -> str:
        return "airline"

    def _fits(self, figures: Floats) -> tuple[Fits, int]:
        return airline.AirlineFits(_prices(figures)), 0

    def _in_target_units(self, figures: Floats, ends: Positions, path: Floats) -> Floats:
        return _twelve_month_change(figures, ends, path)


@dataclass(frozen=True)
class DampedTrend(Estimated):
    """Smoothing with a damped trend: carry on the recent direction, but let it fade."""

    measure: Measure = "rate"

    @property
    def method(self) -> str:
        return "damped_trend"

    @property
    def choices(self) -> Mapping[str, int | float | str]:
        least, most = damped_trend.DAMPING
        return {**super().choices, "least_damping": least, "most_damping": most}

    def _fits(self, figures: Floats) -> tuple[Fits, int]:
        return damped_trend.DampedTrendFits(figures), 0


ESTIMATED: dict[Measure, tuple[Model, ...]] = {
    "level": (Autoregression("level"), Arma()),
    "index": (Autoregression("index"), Airline()),
    "rate": (Autoregression("rate"), DampedTrend()),
}
