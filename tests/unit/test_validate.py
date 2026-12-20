"""Every rule must accept good data and react to a planted fault."""

from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from macrotelos.data.catalogue import Catalogue, SeriesSpec
from macrotelos.data.records import RuleResult, Vintage
from macrotelos.data.validate import check_identity, check_vintages, comparable
from tests.conftest import edited, make_vintage, smooth_index

APRIL, MAY = date(2005, 4, 30), date(2005, 5, 31)


@pytest.fixture
def us(catalogue: Catalogue) -> SeriesSpec:
    return catalogue.series_spec("oecd.stes_rev.USA.M.CP")


@pytest.fixture
def pair(us: SeriesSpec) -> tuple[Vintage, Vintage]:
    """Two ordinary neighbouring editions."""
    index = smooth_index("1975-01", "2005-03")
    return make_vintage(us, APRIL, index[:-1]), make_vintage(us, MAY, index)


def outcomes(spec: SeriesSpec, previous: Vintage, vintage: Vintage) -> dict[str, RuleResult]:
    """Results for the second vintage, by rule."""
    return {r.rule: r for r in check_vintages(spec, [vintage], previous)[1]}


def test_ordinary_editions_pass_every_rule(us: SeriesSpec, pair: tuple[Vintage, Vintage]) -> None:
    checked, results = check_vintages(us, pair, None)
    assert {r.outcome for r in results} == {"pass"}
    assert {r.rule for r in results} == {"V03", "V05", "V06", "V07", "V08", "V09", "V10", "V11"}
    assert [v.history_status for v in checked] == ["full", "full"]


@pytest.mark.parametrize("value", [0.0, -5.0])
def test_v03_impossible_index(us: SeriesSpec, pair: tuple[Vintage, Vintage], value: float) -> None:
    found = outcomes(us, pair[0], edited(pair[1], **{"1990-06": value}))["V03"]
    assert (found.outcome, "1990-06" in found.detail) == ("fail", True)


@pytest.mark.parametrize(("value", "outcome"), [(0.0, "pass"), (100.1, "fail"), (-0.1, "fail")])
def test_v03_rates_run_from_0_to_100(catalogue: Catalogue, value: float, outcome: str) -> None:
    spec = catalogue.series_spec("oecd.stes_rev.USA.M.UNEMP")
    periods = pd.period_range("1975-01", "2005-03", freq="M")
    vintage = make_vintage(spec, APRIL, pd.Series(5.0, index=periods))
    changed = edited(vintage, **{"1990-06": value})
    assert check_vintages(spec, [changed], None)[1][0].outcome == outcome


def test_v05_gap_inside_the_series(us: SeriesSpec, pair: tuple[Vintage, Vintage]) -> None:
    found = outcomes(us, pair[0], edited(pair[1], **{"2004-10": np.nan}))["V05"]
    assert (found.outcome, found.detail) == ("warn", "no figure for 2004-10")


def test_v05_series_that_stops_too_early(us: SeriesSpec, pair: tuple[Vintage, Vintage]) -> None:
    late = replace(pair[1], values=pair[1].values[:-1])
    found = outcomes(us, pair[0], late)["V05"]
    assert found.outcome == "warn"
    assert "ends at 2005-02, 3 periods behind" in found.detail


def test_v06_figure_for_a_period_that_had_not_ended(
    us: SeriesSpec, pair: tuple[Vintage, Vintage]
) -> None:
    future = replace(pair[1], values=smooth_index("1975-01", "2005-06"))
    assert outcomes(us, pair[0], future)["V06"].outcome == "fail"


def test_v07_missing_edition(us: SeriesSpec, pair: tuple[Vintage, Vintage]) -> None:
    july = make_vintage(us, date(2005, 7, 31), smooth_index("1975-01", "2005-05"))
    found = outcomes(us, pair[0], july)["V07"]
    assert (found.outcome, found.detail[:18]) == ("warn", "2 editions missing")


def test_v07_ignores_series_without_monthly_editions(catalogue: Catalogue) -> None:
    spec = catalogue.series_spec("ons.mm23.D7BT")
    a = make_vintage(spec, date(2016, 1, 19), smooth_index("1988-01", "2015-12"))
    b = make_vintage(spec, date(2016, 4, 19), smooth_index("1988-01", "2016-03"))
    assert outcomes(spec, a, b)["V07"].outcome == "pass"


def test_v08_history_cut_short(us: SeriesSpec, pair: tuple[Vintage, Vintage]) -> None:
    cut = replace(pair[1], values=pair[1].values[pair[1].values.index >= pd.Period("1995-01")])
    checked, results = check_vintages(us, [cut], pair[0])
    found = next(r for r in results if r.rule == "V08")
    assert found.outcome == "warn"
    assert "starts at 1995-01, was 1975-01; short" in found.detail
    assert checked[0].history_status == "short"


def test_short_is_judged_series_by_series(catalogue: Catalogue) -> None:
    """UK CPI starts in 1988, so 18 years is all there is. That is not a fault."""
    ons = catalogue.series_spec("ons.mm23.D7BT")
    us = catalogue.series_spec("oecd.stes_rev.USA.M.CP")
    index = smooth_index("1988-01", "2005-12")
    for spec, status in ((ons, "full"), (us, "short")):
        vintage = make_vintage(spec, date(2006, 1, 31), index)
        assert check_vintages(spec, [vintage], None)[0][0].history_status == status


def test_v09_last_period_moves_backwards(us: SeriesSpec, pair: tuple[Vintage, Vintage]) -> None:
    back = replace(pair[1], values=pair[1].values[:-3])
    assert outcomes(us, pair[0], back)["V09"].outcome == "warn"


@pytest.mark.parametrize("factor", [4.0, 0.25])
def test_v10_unexplained_change_of_units(
    us: SeriesSpec, pair: tuple[Vintage, Vintage], factor: float
) -> None:
    scaled = replace(pair[1], values=pair[1].values * factor)
    assert outcomes(us, pair[0], scaled)["V10"].outcome == "fail"


def test_v10_change_of_units_in_the_catalogue(catalogue: Catalogue) -> None:
    spec = catalogue.series_spec("oecd.stes_rev.GBR.Q.B1GQ_Q")
    quarters = pd.period_range("1960Q1", "2002Q2", freq="Q")
    levels = pd.Series(1000 * np.exp(0.006 * np.arange(len(quarters))), index=quarters)
    august = make_vintage(spec, date(2002, 8, 31), levels * 4)
    september = make_vintage(spec, date(2002, 9, 30), levels)
    found = outcomes(spec, august, september)
    assert (found["V10"].outcome, found["V11"].outcome) == ("note", "pass")


def test_v11_new_definition_behind_an_old_label(
    us: SeriesSpec, pair: tuple[Vintage, Vintage]
) -> None:
    """Growth differs by about 0.6 points a year, as CPI and RPI do, while levels look alike."""
    other = replace(pair[1], values=smooth_index("1975-01", "2005-03", growth=0.0025))
    found = outcomes(us, pair[0], other)["V11"]
    assert found.outcome == "fail"
    assert "definition has probably changed" in found.detail


def test_v11_definition_change_in_the_catalogue(catalogue: Catalogue) -> None:
    spec = catalogue.series_spec("oecd.stes_rev.GBR.M.CP")
    rpi = make_vintage(spec, date(2007, 2, 28), smooth_index("1975-01", "2006-12", 0.003))
    cpi = make_vintage(spec, date(2007, 3, 31), smooth_index("1975-01", "2007-01", 0.002))
    found = outcomes(spec, rpi, cpi)["V11"]
    assert (found.outcome, found.detail.endswith("now GBR.CPI")) == ("note", True)


def test_v11_ordinary_revisions_are_accepted(catalogue: Catalogue) -> None:
    spec = catalogue.series_spec("oecd.stes_rev.USA.Q.B1GQ_Q")
    quarters = pd.period_range("1960Q1", "2005Q1", freq="Q")
    noise = np.random.default_rng(1).normal(0, 0.0008, len(quarters))
    trend = 0.008 * np.arange(len(quarters))
    a = make_vintage(spec, APRIL, pd.Series(1000 * np.exp(trend), index=quarters))
    b = make_vintage(spec, MAY, pd.Series(1000 * np.exp(trend + noise), index=quarters))
    assert outcomes(spec, a, b)["V11"].outcome == "pass"


def test_v12_new_base_year_is_noted_and_growth_survives(
    us: SeriesSpec, pair: tuple[Vintage, Vintage]
) -> None:
    rebased = replace(pair[1], values=pair[1].values * 0.92)
    found = outcomes(us, pair[0], rebased)
    assert (found["V12"].outcome, found["V10"].outcome, found["V11"].outcome) == (
        "note",
        "pass",
        "pass",
    )


def test_vintages_with_nothing_in_common_fail(
    us: SeriesSpec, pair: tuple[Vintage, Vintage]
) -> None:
    early = replace(pair[0], values=smooth_index("1960-01", "1970-01"))
    assert outcomes(us, early, pair[1])["V10"].outcome == "fail"


def test_comparable_never_bridges_a_gap() -> None:
    """A missing month must not turn a 13-month change into a 12-month one."""
    index = smooth_index("2024-01", "2026-12")
    index[index.index == pd.Period("2025-10")] = np.nan
    rates = comparable(index, "index")
    missing = [str(p) for p in rates.index[rates.isna()]]
    assert missing == [*[f"2024-{m:02d}" for m in range(1, 13)], "2025-10", "2026-10"]


class TestIdentity:
    """V14: is the series really what it claims to be?"""

    @pytest.fixture
    def spec(self, catalogue: Catalogue) -> SeriesSpec:
        return catalogue.series_spec("oecd.stes_rev.GBR.M.CP")

    def check(
        self, catalogue: Catalogue, spec: SeriesSpec, mine: pd.Series, theirs: pd.Series
    ) -> RuleResult:
        vintage = make_vintage(spec, date(2018, 5, 31), mine)
        return check_identity(
            spec, catalogue.definition("GBR.CPI"), vintage, theirs, pd.Period("1988-01", "M")
        )

    def test_a_match_passes(self, catalogue: Catalogue, spec: SeriesSpec) -> None:
        index = smooth_index("1960-01", "2018-03")
        assert self.check(catalogue, spec, index, comparable(index, "index")).outcome == "pass"

    def test_an_old_splice_cannot_hide_behind_a_recent_match(
        self, catalogue: Catalogue, spec: SeriesSpec
    ) -> None:
        index = smooth_index("1960-01", "2018-03")
        truth = comparable(index, "index")
        truth[truth.index < pd.Period("1995-01")] += 1.0
        found = self.check(catalogue, spec, index, truth)
        assert (found.outcome, "1990–1994" in found.detail) == ("fail", True)

    def test_history_without_a_reference_is_reported(
        self, catalogue: Catalogue, spec: SeriesSpec
    ) -> None:
        index = smooth_index("1960-01", "2018-03")
        recent = comparable(index, "index")[pd.period_range("2010-01", "2018-03", freq="M")]
        found = self.check(catalogue, spec, index, recent)
        assert found.outcome == "warn"
        assert "1989-01 to 2009-12 could not be checked" in found.detail

    def test_a_few_odd_months_only_warn(self, catalogue: Catalogue, spec: SeriesSpec) -> None:
        index = smooth_index("1960-01", "2018-03")
        truth = comparable(index, "index")
        truth[truth.index == pd.Period("2001-07")] += 0.5
        found = self.check(catalogue, spec, index, truth)
        assert (found.outcome, "1 single periods differ" in found.detail) == ("warn", True)

    def test_no_overlap_fails(self, catalogue: Catalogue, spec: SeriesSpec) -> None:
        index = smooth_index("1960-01", "2018-03")
        other = pd.Series([1.0], index=pd.period_range("1950-01", "1950-01", freq="M"))
        assert self.check(catalogue, spec, index, other).outcome == "fail"
