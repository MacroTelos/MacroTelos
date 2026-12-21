"""Dates and horizons, against cases worked out by hand on a calendar."""

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from macrotelos.core.errors import AlreadyPublishedError, LookAheadError
from macrotelos.core.periods import Frequency
from macrotelos.forecasting.origins import is_origin, kind_of, origins_between, plan

# Forecast made on, last published period, horizon, period forecast, steps.
QUARTERS = [
    ("2005-03-31", "2004Q4", 0, "2005Q1", 1),
    ("2005-03-31", "2004Q4", 1, "2005Q2", 2),
    ("2005-03-31", "2004Q4", 2, "2005Q3", 3),
    ("2005-03-31", "2004Q4", 4, "2006Q1", 5),
    ("2005-12-31", "2005Q3", 0, "2005Q4", 1),
    ("2005-12-31", "2005Q3", 1, "2006Q1", 2),  # across a year end
    ("2005-12-31", "2005Q3", 4, "2006Q4", 5),
    ("2019-09-30", "2019Q2", 1, "2019Q4", 2),
    ("2019-12-31", "2019Q3", 1, "2020Q1", 2),  # made in the main sample, about the pandemic
    ("2008-06-30", "2007Q4", 0, "2008Q2", 2),  # a figure that came out late
]
MONTHS = [
    ("2010-06-30", "2010-05", 0, "2010-06", 1),  # US unemployment, one month behind
    ("2010-06-30", "2010-05", 1, "2010-07", 2),
    ("2010-06-30", "2010-04", 0, "2010-06", 2),  # US unemployment, two months behind
    ("2010-06-30", "2010-04", 3, "2010-09", 5),
    ("2010-12-31", "2010-11", 1, "2011-01", 2),
    ("2010-12-31", "2010-10", 12, "2011-12", 14),
    ("2010-03-31", "2009-11", 0, "2010-03", 4),  # UK unemployment, four months behind
    ("2010-03-31", "2009-11", 1, "2010-04", 5),
    ("2010-03-31", "2009-11", 3, "2010-06", 7),
    ("2010-03-31", "2009-11", 6, "2010-09", 10),
    ("2010-03-31", "2009-11", 12, "2011-03", 16),
    ("2011-01-31", "2010-09", 0, "2011-01", 4),
    ("2010-12-31", "2010-08", 1, "2011-01", 5),
    ("2011-11-30", "2011-05", 0, "2011-11", 6),  # the month when UK figures stepped back
    ("2005-01-31", "2004-11", 0, "2005-01", 2),  # US inflation
    ("2005-01-31", "2004-11", 3, "2005-04", 5),
    ("2005-01-31", "2004-11", 12, "2006-01", 14),
    ("2008-02-29", "2007-12", 0, "2008-02", 2),  # leap years
    ("2012-02-29", "2011-12", 12, "2013-02", 14),
    ("2018-05-31", "2018-03", 0, "2018-05", 2),  # UK inflation, last OECD edition used
    ("2018-06-30", "2018-05", 0, "2018-06", 1),  # UK inflation, first ONS version used
    ("2018-06-30", "2018-05", 6, "2018-12", 7),
    ("2018-12-31", "2018-11", 1, "2019-01", 2),
    ("2026-11-30", "2026-10", 3, "2027-02", 4),
]


@pytest.mark.parametrize(
    ("frequency", "case"), [("Q", c) for c in QUARTERS] + [("M", c) for c in MONTHS]
)
def test_period_and_steps(frequency: Frequency, case: tuple[str, str, int, str, int]) -> None:
    made, published, horizon, period, steps = case
    task = plan(date.fromisoformat(made), pd.Period(published, freq=frequency), horizon)
    assert (str(task.period), task.steps, task.horizon) == (period, steps, horizon)
    assert task.kind == ("nowcast" if horizon == 0 else "forecast")


def test_there_are_at_least_thirty_cases() -> None:
    assert len({*QUARTERS, *MONTHS}) == len(QUARTERS) + len(MONTHS) >= 30


def test_a_period_that_is_over_cannot_be_a_horizon() -> None:
    with pytest.raises(ValueError, match="already over"):
        kind_of(-1)
    with pytest.raises(ValueError, match="already over"):
        plan(date(2010, 3, 31), pd.Period("2009-11", "M"), -1)


def test_a_published_figure_is_never_forecast() -> None:
    with pytest.raises(AlreadyPublishedError, match="2010-03 was already published"):
        plan(date(2010, 3, 31), pd.Period("2010-03", "M"), 0)


def test_a_figure_cannot_exist_before_its_period_ends() -> None:
    with pytest.raises(LookAheadError, match="2010-04 had not ended"):
        plan(date(2010, 3, 31), pd.Period("2010-04", "M"), 1)


def test_forecasts_are_made_at_the_end_of_a_month_or_quarter() -> None:
    assert is_origin(date(2012, 2, 29), "M")
    assert not is_origin(date(2012, 2, 28), "M")
    assert is_origin(date(2012, 6, 30), "Q")
    assert not is_origin(date(2012, 4, 30), "Q")
    with pytest.raises(ValueError, match="end of a quarter"):
        plan(date(2012, 4, 30), pd.Period("2011Q4", "Q"), 0)
    with pytest.raises(ValueError, match="end of a month"):
        plan(date(2012, 4, 29), pd.Period("2012-02", "M"), 0)


def test_origins_stop_where_the_data_stop() -> None:
    downloaded = datetime(2026, 12, 20, 12, tzinfo=UTC)
    days = origins_between(date(2026, 1, 1), date(2026, 11, 1), downloaded)
    assert days[0] == date(2026, 1, 31)
    assert days[-1] == date(2026, 11, 30)
    assert len(days) == 11
    with pytest.raises(LookAheadError, match="last downloaded on 2026-12-20"):
        origins_between(date(2026, 1, 1), date(2026, 12, 1), downloaded)
    with pytest.raises(ValueError, match="is after"):
        origins_between(date(2026, 3, 1), date(2026, 2, 1), downloaded)
