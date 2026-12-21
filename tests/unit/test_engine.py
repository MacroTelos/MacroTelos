"""From what was known to finished forecasts, and then to a count of what can be scored."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.periods import month_end
from macrotelos.data.pipeline import Workspace
from macrotelos.forecasting.engine import kind_of_target, make_forecasts
from macrotelos.forecasting.outcomes import OutcomeBook
from macrotelos.forecasting.records import Forecast
from macrotelos.forecasting.scoreable import era_of, list_scoreable
from tests.conftest import NOW


def made_on(space: Workspace, day: date) -> list[Forecast]:
    return make_forecasts(space.known_at(day), space.catalogue, NOW)


def test_every_planned_forecast_is_returned(full_demo: Workspace) -> None:
    """Two countries. GDP: 3 methods, 4 horizons. Prices: 2 by 5. Unemployment: 1 by 5."""
    assert len(made_on(full_demo, date(2012, 6, 30))) == 2 * (3 * 4 + 2 * 5 + 5) == 54
    assert len(made_on(full_demo, date(2012, 7, 31))) == 2 * (2 * 5 + 5) == 30
    assert len({f.key for f in made_on(full_demo, date(2012, 6, 30))}) == 54


def test_a_forecast_records_where_it_came_from(full_demo: Workspace) -> None:
    day = date(2012, 6, 30)
    known = full_demo.known_at(day)
    for forecast in make_forecasts(known, full_demo.catalogue, NOW):
        view = known.series(forecast.target)
        values = view.values.dropna()
        assert (forecast.status, forecast.reason, forecast.made_at) == ("made", "", NOW)
        assert (forecast.origin, forecast.evidence) == (day, "pseudo_real_time_vintage")
        assert forecast.vintage_id == view.vintage.vintage_id
        assert forecast.known_from == view.vintage.known_from
        assert forecast.data_sha256 == view.vintage.content_sha256
        assert forecast.definition_id == view.vintage.definition_id
        assert forecast.credit == "SYNTHETIC DATA made by MacroTelos. Not real statistics."
        assert (forecast.sample_first, forecast.sample_last) == (
            str(values.index[0]),
            str(values.index[-1]),
        )
        assert forecast.sample_figures == len(values)
        assert forecast.errors_used is not None
        assert forecast.errors_used >= 40
        assert len(forecast.code_sha256) == 64
        assert json.loads(forecast.settings)["history_from"] == 1960
        low, high = forecast.lower_95, forecast.upper_95
        assert low is not None
        assert high is not None
        assert low < (forecast.lower_80 or 0) < (forecast.centre or 0) < (forecast.upper_80 or 0)
        assert (forecast.upper_80 or 0) < high


def test_uk_inflation_before_its_first_edition_says_why(full_demo: Workspace) -> None:
    refused = [f for f in made_on(full_demo, date(2007, 2, 28)) if f.status == "not_made"]
    assert len(refused) == 10
    assert {f.target for f in refused} == {"GBR.cpi"}
    assert all("GBR.cpi" in f.reason and f.centre is None for f in refused)
    assert all(f.status == "made" for f in made_on(full_demo, date(2007, 3, 31)))


def test_only_the_end_of_a_month_is_a_forecast_date(full_demo: Workspace) -> None:
    for when in (date(2012, 6, 29), datetime(2012, 6, 30, 9, tzinfo=UTC)):
        with pytest.raises(ValueError, match="not the end of a month"):
            make_forecasts(full_demo.known_at(when), full_demo.catalogue, NOW)


def test_history_starts_in_1960_even_if_an_edition_starts_earlier(full_demo: Workspace) -> None:
    known = full_demo.known_at(date(2012, 6, 30))
    view = known.series("USA.gdp")
    early = pd.Series(5.0, index=pd.period_range("1955Q1", "1959Q4", freq="Q"))
    known._views["USA.gdp"] = replace(view, _values=pd.concat([early, view.values]))
    changed = make_forecasts(known, full_demo.catalogue, NOW)
    assert changed == made_on(full_demo, date(2012, 6, 30))


def test_the_uncollected_month_is_marked_where_it_is_used(full_demo: Workspace) -> None:
    """US prices for October 2025 were never collected, in the demonstration as in reality.

    At the end of June 2026 the newest figure is for April. Forecasts for June, July and September
    are measured from 2025 months that exist, and cover no October. Later ones do cover one, and
    the usual change for October and November now includes the gap.
    """
    made = made_on(full_demo, date(2026, 6, 30))
    assert {(f.target, f.model, f.period) for f in made if f.bridged} == {
        ("USA.cpi", "base_effect", "2026-12"),
        ("USA.cpi", "base_effect", "2027-06"),
    }
    assert not any(f.bridged for f in made_on(full_demo, date(2025, 9, 30)))


def test_counting_lists_every_gap(full_demo: Workspace) -> None:
    months = pd.period_range("2005-01", "2007-12", freq="M")
    known = {m: full_demo.known_at(month_end(m.year, m.month)) for m in months}
    made = [
        f
        for m in months[:24]
        for f in make_forecasts(known[m], full_demo.catalogue, NOW)
        if f.target in {"USA.gdp", "GBR.cpi"} and f.horizon <= 1
    ]
    dropped = next(f for f in made if f.target == "USA.gdp" and f.period == "2005Q3")
    made.remove(dropped)
    books = {
        t.id: OutcomeBook(t.id, kind_of_target(full_demo.catalogue, t)[1], known)
        for t in full_demo.catalogue.targets
    }
    table = list_scoreable(made, books, pd.Period("2006-12", "M"), ("plus_3_months",))
    table = table[table["horizon"] <= 1]
    assert (table["scoreable"] == (table["reason"] == "")).all()
    prices = table[table["target"] == "GBR.cpi"]
    assert len(prices) == 2 * 2 * 24
    assert not prices["scoreable"].any()
    assert prices["reason"].str.startswith("no forecast").all()
    missing = table[table["reason"] == "no forecast was stored"]
    gdp = missing[missing["target"] == "USA.gdp"]
    assert sorted(gdp["period"]) == ["2005Q1"] * 3 + ["2005Q3"]
    assert era_of(pd.Period("2020-01", "M")) == "2020-2021"
    with pytest.raises(ValueError, match="before 2005"):
        era_of(pd.Period("2004-12", "M"))


def test_the_engine_reports_plain_numbers(full_demo: Workspace) -> None:
    """NumPy types would not survive storage unchanged."""
    for forecast in made_on(full_demo, date(2012, 6, 30)):
        for value in vars(forecast).values():
            assert not isinstance(value, np.generic)
