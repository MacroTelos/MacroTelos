"""Forecasts from the real editions. These tests count. They never measure accuracy.

The expected counts were approved before the forecasting code existed. Run them with:

    uv run pytest -m realdata
"""

from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from macrotelos.core.config import load_settings
from macrotelos.core.periods import month_end
from macrotelos.data.pipeline import Workspace
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.engine import kind_of_target, make_forecasts
from macrotelos.forecasting.origins import origins_between
from macrotelos.forecasting.outcomes import OutcomeBook
from macrotelos.forecasting.records import Forecast
from macrotelos.forecasting.scoreable import list_scoreable

pytestmark = pytest.mark.realdata
LAST = pd.Period("2026-12", "M")
NOW = datetime(2026, 12, 20, 18, tzinfo=UTC)
MONTHLY, QUARTERLY = (0, 1, 3, 6, 12), (0, 1, 2, 4)
# Outcomes three months after first publication, at each horizon, for each era.
COUNTS = {
    "GBR.gdp": [dict.fromkeys(QUARTERLY, n) for n in (60, 8, 18)],
    "USA.gdp": [dict.fromkeys(QUARTERLY, n) for n in (60, 8, 18)],
    "USA.cpi": [dict.fromkeys(MONTHLY, n) for n in (180, 24, 54)],
    "GBR.cpi": [
        dict(zip(MONTHLY, (154, 153, 151, 148, 142), strict=True)),
        dict.fromkeys(MONTHLY, 24),
        dict.fromkeys(MONTHLY, 56),
    ],
    "GBR.unemployment": [dict.fromkeys(MONTHLY, n) for n in (180, 24, 53)],
    "USA.unemployment": [dict.fromkeys(MONTHLY, n) for n in (180, 24, 55)],
}


@pytest.fixture(scope="module")
def real() -> Iterator[Workspace]:
    settings = load_settings({})
    if not (settings.data_dir / "macrotelos.duckdb").exists():
        pytest.skip("no real data on this computer")
    with Workspace.open(settings) as workspace:
        if len(workspace.store.summary()) < 7:
            pytest.skip("OECD or ONS data is not loaded")
        yield workspace


@pytest.fixture(scope="module")
def forecasts(real: Workspace) -> list[Forecast]:
    days = origins_between(date(2004, 1, 1), date(2026, 11, 1), NOW)
    return [
        forecast
        for day in days
        for forecast in make_forecasts(real.known_at(day), real.catalogue, NOW, BENCHMARKS)
    ]


@pytest.fixture(scope="module")
def table(real: Workspace, forecasts: list[Forecast]) -> pd.DataFrame:
    months = pd.period_range("2003-01", LAST, freq="M")
    known = {m: real.known_at(month_end(m.year, m.month)) for m in months}
    books = {
        t.id: OutcomeBook(t.id, kind_of_target(real.catalogue, t)[1], known)
        for t in real.catalogue.targets
    }
    return list_scoreable(forecasts, books, LAST)


def test_2a_criterion_2_the_approved_counts(table: pd.DataFrame) -> None:
    main = table[table["rule"] == "plus_3_months"]
    found = main.groupby(["target", "model", "era", "horizon"])["scoreable"].sum().to_dict()
    groups = {(str(r.target), str(r.model)) for r in main.itertuples()}
    assert len(groups) == 12
    eras = ("2005-2019", "2020-2021", "2022 on")
    for target, model in groups:
        for era, expected in zip(eras, COUNTS[target], strict=True):
            counts = {h: found[(target, model, era, h)] for h in expected}
            assert counts == expected, (target, model, era)


def test_2a_criterion_2_every_gap_has_a_reason(table: pd.DataFrame) -> None:
    assert (table["scoreable"] == (table["reason"] == "")).all()
    reasons: dict[str, set[str]] = defaultdict(set)
    early = table[(table["era"] != "2022 on") & ~table["scoreable"]]
    for row in early.itertuples():
        reasons[str(row.reason)].add(str(row.target))
    # Before 2022 the only gap is UK inflation before its first edition, in March 2007.
    assert set().union(*reasons.values()) == {"GBR.cpi"}
    assert all("GBR.cpi" in reason for reason in reasons)


def test_every_outcome_rule_works_in_the_main_period(table: pd.DataFrame) -> None:
    main = table[(table["era"] == "2005-2019") & (table["target"] != "GBR.cpi")]
    assert main["scoreable"].all()
    assert main["rule"].nunique() == 4


def test_months_never_collected_are_not_scored(table: pd.DataFrame) -> None:
    def reasons(target: str, period: str) -> set[str]:
        chosen = table[(table["target"] == target) & (table["period"] == period)]
        return set(chosen["reason"])

    assert reasons("USA.cpi", "2025-10") == {"no outcome: it was never collected"}
    assert reasons("USA.unemployment", "2025-10") == {"no outcome: it was never collected"}
    assert any(
        "change from 2025-10, which was never collected" in r for r in reasons("USA.cpi", "2026-10")
    )


def test_2a_criterion_3_one_forecast_per_outcome_and_before_it_was_out(
    forecasts: list[Forecast],
) -> None:
    made = [f for f in forecasts if f.status == "made"]
    assert len({(f.target, f.model, f.horizon, f.period) for f in forecasts}) == len(forecasts)
    for forecast in made:
        assert forecast.known_from is not None
        assert forecast.known_from.date() <= forecast.origin
        assert (forecast.steps or 0) >= 1
        assert str(forecast.sample_last) < forecast.period
    refused = {
        (f.target, f.origin < date(2007, 3, 31)) for f in forecasts if f.status == "not_made"
    }
    assert refused == {("GBR.cpi", True)}


def test_2a_criterion_6_no_two_benchmarks_are_the_same(forecasts: list[Forecast]) -> None:
    centres: dict[tuple[str, date, int], set[float]] = defaultdict(set)
    models: dict[str, set[str]] = defaultdict(set)
    for f in forecasts:
        if f.centre is not None:
            centres[f.target, f.origin, f.horizon].add(round(f.centre, 9))
            models[f.target].add(f.model)
    for target, names in models.items():
        distinct = [len(c) == len(names) for (name, _, _), c in centres.items() if name == target]
        assert sum(distinct) > 0.95 * len(distinct), target


def test_there_are_enough_past_errors_from_the_start(forecasts: list[Forecast]) -> None:
    fewest = {
        target: min(
            f.errors_used or 0 for f in forecasts if f.target == target and f.status == "made"
        )
        for target in COUNTS
    }
    assert fewest["GBR.unemployment"] == 63
    assert all(n >= 131 for target, n in fewest.items() if target != "GBR.unemployment")
