"""When forecasts are made, and which period each one is about.

An *origin* is the last day of a month, or of a quarter for GDP. A *horizon* counts whole periods
from the one that contains the origin. Horizon 0 is the period just ending, whose figure is not
out yet: a *nowcast*. Horizon 1 and above are *forecasts*.

Publication is late, so a model must look further ahead than the horizon. *Steps* counts from the
last published period. At the end of March 2010 the newest UK unemployment figure was for November
2009, so a forecast for June 2010 has a horizon of 3 but needs 7 steps.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

import pandas as pd

from macrotelos.core.errors import AlreadyPublishedError, LookAheadError
from macrotelos.core.periods import Frequency, cutoff, month_end

Kind = Literal["nowcast", "forecast"]

HORIZONS: dict[Frequency, tuple[int, ...]] = {"Q": (0, 1, 2, 4), "M": (0, 1, 3, 6, 12)}


@dataclass(frozen=True)
class Task:
    """One period to forecast from one origin."""

    horizon: int
    steps: int
    period: pd.Period

    @property
    def kind(self) -> Kind:
        return kind_of(self.horizon)


def kind_of(horizon: int) -> Kind:
    """Name a horizon. Zero is a nowcast and anything later is a forecast."""
    if horizon < 0:
        raise ValueError("a horizon cannot be negative: that period is already over")
    return "nowcast" if horizon == 0 else "forecast"


def is_origin(day: date, frequency: Frequency) -> bool:
    """Say whether forecasts of this frequency are made on this day."""
    last_day = day == month_end(day.year, day.month)
    return last_day and (frequency == "M" or day.month % 3 == 0)


def origins_between(first: date, last: date, known_until: datetime) -> list[date]:
    """Return every month end from the month of `first` to the month of `last`.

    `known_until` is when the data were last downloaded. Nothing after it can be an origin, because
    the forecast would claim to use editions that were never loaded.
    """
    months = pd.period_range(pd.Period(first, "M"), pd.Period(last, "M"), freq="M")
    days = [month_end(m.year, m.month) for m in months]
    if not days:
        raise ValueError(f"{first} is after {last}")
    if cutoff(days[-1]) > known_until:
        raise LookAheadError(
            f"The data were last downloaded on {known_until.date()}, so no forecast can be dated "
            f"{days[-1]}. Choose an earlier month, or download newer data after that month ends."
        )
    return days


def plan(origin: date, last_published: pd.Period, horizon: int) -> Task:
    """Work out the period and the number of steps for one horizon."""
    kind_of(horizon)
    frequency: Frequency = "Q" if last_published.freqstr.startswith("Q") else "M"
    if not is_origin(origin, frequency):
        raise ValueError(
            f"{origin} is not the end of a {'quarter' if frequency == 'Q' else 'month'}"
        )
    if last_published.end_time.date() > origin:
        raise LookAheadError(f"{last_published} had not ended by {origin}, so no figure can exist")
    period = pd.Period(origin, freq=frequency) + horizon
    steps = int(period.ordinal - last_published.ordinal)
    if steps < 1:
        raise AlreadyPublishedError(f"{period} was already published on {origin}")
    return Task(horizon, steps, period)
