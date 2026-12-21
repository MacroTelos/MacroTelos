"""Dates and periods.

One rule decides what was known when: a date means the *end* of that day in UTC. A vintage dated
only to the day becomes known at the end of that day, so `as_of` for 31 March includes an edition
dated 31 March and nothing later.
"""

import calendar
import re
from datetime import UTC, date, datetime, time
from typing import Literal

import numpy as np
import numpy.typing as npt
import pandas as pd

Frequency = Literal["M", "Q"]
# What a series measures: prices as an index, output as a level, or a rate already in percent.
Measure = Literal["index", "level", "rate"]

PERIODS_PER_YEAR: dict[Frequency, int] = {"M": 12, "Q": 4}
_LABEL: dict[Frequency, re.Pattern[str]] = {
    "M": re.compile(r"(\d{4})-(0[1-9]|1[0-2])"),
    "Q": re.compile(r"(\d{4})-Q([1-4])"),
}


def end_of_day(day: date) -> datetime:
    """Return the last microsecond of `day` in UTC."""
    return datetime.combine(day, time.max, tzinfo=UTC)


def cutoff(as_of: date | datetime) -> datetime:
    """Turn an `as_of` argument into an exact UTC moment. A plain date means the end of that day."""
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None:
            raise ValueError("as_of needs a time zone, for example datetime(..., tzinfo=UTC)")
        return as_of.astimezone(UTC)
    return end_of_day(as_of)


def month_end(year: int, month: int) -> date:
    """Return the last day of a month."""
    return date(year, month, calendar.monthrange(year, month)[1])


def ordinals(labels: pd.Series, frequency: Frequency) -> npt.NDArray[np.int64]:
    """Convert labels such as `2005-03` or `2005-Q1` to period numbers counted from 1970.

    Raises ValueError naming the first label that does not fit the frequency.
    """
    codes, unique = pd.factorize(labels)
    per_year = PERIODS_PER_YEAR[frequency]
    numbers = np.empty(len(unique), dtype=np.int64)
    for i, label in enumerate(unique):
        match = _LABEL[frequency].fullmatch(str(label))
        if match is None:
            raise ValueError(f"{label!r} is not a valid {frequency} period")
        numbers[i] = (int(match[1]) - 1970) * per_year + int(match[2]) - 1
    return numbers[codes] if len(unique) else numbers


def period_index(numbers: npt.NDArray[np.int64], frequency: Frequency) -> pd.PeriodIndex:
    """Build a pandas index from period numbers counted from 1970."""
    return pd.PeriodIndex.from_ordinals(numbers, freq=frequency)


def periods_behind(last: pd.Period, issued_on: date, frequency: Frequency) -> int:
    """Count the periods between the last observation and the period in which it was published."""
    return int(pd.Period(issued_on, freq=frequency).ordinal - last.ordinal)
