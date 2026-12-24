"""From what was known to finished forecasts, and then to a count of what can be scored."""

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.periods import month_end
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.demo import load_demo, open_demo
from macrotelos.data.information import InformationSet
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import Workspace
from macrotelos.data.synthetic import SyntheticWorld, synthetic_catalogue
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.engine import (
    MODELS,
    code_fingerprint,
    kind_of_target,
    make_for_dates,
    make_forecasts,
)
from macrotelos.forecasting.outcomes import OutcomeBook
from macrotelos.forecasting.records import Forecast
from macrotelos.forecasting.scoreable import era_of, list_scoreable
from tests.conftest import NOW


def made_on(space: Workspace, day: date) -> list[Forecast]:
    return make_forecasts(space.known_at(day), space.catalogue, NOW, BENCHMARKS)


def test_every_planned_forecast_is_returned(full_demo: Workspace) -> None:
    """Two countries. GDP: 3 methods, 4 horizons. Prices: 2 by 5. Unemployment: 1 by 5."""
    assert len(made_on(full_demo, date(2012, 6, 30))) == 2 * (3 * 4 + 2 * 5 + 5) == 54
    assert len(made_on(full_demo, date(2012, 7, 31))) == 2 * (2 * 5 + 5) == 30
    assert len({f.key for f in made_on(full_demo, date(2012, 6, 30))}) == 54


def test_a_forecast_records_where_it_came_from(full_demo: Workspace) -> None:
    day = date(2012, 6, 30)
    known = full_demo.known_at(day)
    for forecast in make_forecasts(known, full_demo.catalogue, NOW, BENCHMARKS):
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
    changed = make_forecasts(known, full_demo.catalogue, NOW, BENCHMARKS)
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
        for f in make_forecasts(known[m], full_demo.catalogue, NOW, BENCHMARKS)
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


# With every model. This world is short, because each one estimates again at every past date.


@pytest.fixture(scope="module")
def short(
    catalogue: Catalogue, licences: LicenceBook, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[InformationSet]:
    folder = tmp_path_factory.mktemp("short")
    with open_demo(catalogue, licences, folder, in_memory=True) as space:
        load_demo(space, SyntheticWorld(first_year=1996, first_edition="2019-05"))
        yield space.known_at(date(2019, 6, 30))


@pytest.fixture(scope="module")
def every_model(short: InformationSet, catalogue: Catalogue) -> list[Forecast]:
    return make_forecasts(short, synthetic_catalogue(catalogue), NOW)


def test_every_model_runs_on_every_target(every_model: list[Forecast]) -> None:
    """Two countries. GDP: 5 methods, 4 horizons. Prices: 4 by 5. Unemployment: 3 by 5."""
    assert len(every_model) == 2 * (5 * 4 + 4 * 5 + 3 * 5) == 110
    assert {f.status for f in every_model} == {"made"}
    for forecast in every_model:
        if forecast.model in {m.name for models in BENCHMARKS.values() for m in models}:
            assert forecast.parameters is None
            continue
        assert forecast.software is not None
        assert "statsmodels 0.15" in forecast.software
        assert json.loads(forecast.parameters or "")
        assert json.loads(forecast.settings)["model"]["refit_every"] == 1
        # One fit for each past forecast that has an outcome.
        assert forecast.refits == forecast.errors_used
        assert (forecast.refits_failed, forecast.carried, forecast.unfitted) == ("", "", "")


def test_new_models_leave_the_benchmarks_as_they_were(
    short: InformationSet, every_model: list[Forecast], catalogue: Catalogue
) -> None:
    alone = make_forecasts(short, synthetic_catalogue(catalogue), NOW, BENCHMARKS)
    names = {f.model for f in alone}
    assert [f for f in every_model if f.model in names] == alone


def test_dates_side_by_side_give_the_same_forecasts_in_the_same_order(
    full_demo: Workspace,
) -> None:
    days = [date(2012, 6, 30), date(2012, 7, 31), date(2012, 8, 31)]
    known = [full_demo.known_at(day) for day in days]
    one, two = (
        list(make_for_dates(known, full_demo.catalogue, NOW, BENCHMARKS, workers))
        for workers in (1, 2)
    )
    assert one == two
    assert [{f.origin for f in made} for made in one] == [{day} for day in days]


def test_the_code_fingerprint_covers_the_estimation_code(monkeypatch: pytest.MonkeyPatch) -> None:
    before = code_fingerprint()
    real = Path.read_bytes
    for name in ("search.py", "engine.py"):

        def edited(path: Path, name: str = name) -> bytes:
            return real(path) + (b"# edited" if path.name == name else b"")

        monkeypatch.setattr(Path, "read_bytes", edited)
        assert code_fingerprint() != before
    assert [m.name for m in MODELS["level"]][-2:] == ["ar_bic", "arma_11"]
