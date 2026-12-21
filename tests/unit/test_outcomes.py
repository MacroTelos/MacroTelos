"""Each definition of the outcome must read the right edition, or say why it cannot."""

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.errors import NoVintageError
from macrotelos.core.periods import Measure, month_end
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.information import information_set
from macrotelos.data.licence import LicenceBook
from macrotelos.data.store import Store
from macrotelos.data.synthetic import synthetic_catalogue
from macrotelos.forecasting.outcomes import MAIN_RULE, OutcomeBook, Rule
from tests.conftest import artifact, make_vintage

EDITIONS = pd.period_range("2009-11", "2012-12", freq="M")
NEWEST = EDITIONS[-1]
SERIES = {"USA.gdp": "Q.B1GQ_Q", "USA.cpi": "M.CP", "USA.unemployment": "M.UNEMP"}
BookMaker = Callable[..., OutcomeBook]


def mark(month: pd.Period) -> float:
    """The change every figure in an edition shows. It tells us which edition was read."""
    return float(month.ordinal - EDITIONS[0].ordinal + 1)


def figures(target: str, month: pd.Period) -> pd.Series:
    """One edition. All of its growth rates, or all of its rates, equal its mark."""
    if target == "USA.gdp":
        last = (month - 2 + 1).asfreq("Q") - 1  # quarters that ended at least two months ago
        periods = pd.period_range("1990Q1", last, freq="Q")
        return pd.Series(np.exp(mark(month) / 100 * np.arange(len(periods))), index=periods)
    periods = pd.period_range("1990-01", month - 1, freq="M")
    if target == "USA.unemployment":
        return pd.Series(mark(month), index=periods)
    return pd.Series(np.exp(mark(month) / 1200 * np.arange(len(periods))), index=periods)


@pytest.fixture
def book(catalogue: Catalogue, licences: LicenceBook) -> BookMaker:
    made_up = synthetic_catalogue(catalogue)

    def make(
        target: str, measure: Measure, change: Callable[[pd.Series, pd.Period], pd.Series] | None
    ) -> OutcomeBook:
        spec = made_up.series_spec(f"synthetic.oecd.stes_rev.USA.{SERIES[target]}")
        vintages = []
        for month in EDITIONS:
            values = figures(target, month)
            values = change(values, month) if change else values
            vintages.append(make_vintage(spec, month_end(month.year, month.month), values))
        with Store(":memory:", licences) as store:
            store.append([artifact()], made_up.series, vintages, [])
            known = {
                m: information_set(store, made_up, licences, month_end(m.year, m.month))
                for m in EDITIONS
            }
        return OutcomeBook(target, measure, known)

    return make


# Published first in May 2010. Three months later is August. The quarter ended in March, so 24
# months after that is March 2012.
@pytest.mark.parametrize(
    ("rule", "edition"),
    [
        ("earliest", "2010-05"),
        ("plus_3_months", "2010-08"),
        ("plus_24_months", "2012-03"),
        ("latest", "2012-12"),
    ],
)
def test_each_rule_reads_its_own_edition(book: BookMaker, rule: Rule, edition: str) -> None:
    gdp = book("USA.gdp", "level", None)
    outcome = gdp.find(pd.Period("2010Q1", "Q"), rule, "USA.GDP", NEWEST)
    assert outcome.value == pytest.approx(mark(pd.Period(edition, "M")), abs=1e-9)
    assert outcome.vintage_id == f"ed:{edition.replace('-', '')}"
    assert outcome.reason == ""


def test_prices_and_rates_use_the_same_rules(book: BookMaker) -> None:
    july = pd.Period("2010-07", "M")  # first published in August, so read in November
    for target, measure, definition in [
        ("USA.cpi", "index", "USA.CPI"),
        ("USA.unemployment", "rate", "USA.UNEMP"),
    ]:
        outcome = book(target, measure, None).find(july, MAIN_RULE, definition, NEWEST)
        assert outcome.value == pytest.approx(mark(pd.Period("2010-11", "M")), abs=1e-9)


def test_latest_is_the_edition_that_was_named(book: BookMaker) -> None:
    gdp = book("USA.gdp", "level", None)
    named = pd.Period("2011-02", "M")
    outcome = gdp.find(pd.Period("2010Q1", "Q"), "latest", "USA.GDP", named)
    assert outcome.vintage_id == "ed:201102"
    early = gdp.find(pd.Period("2010Q1", "Q"), "latest", "USA.GDP", pd.Period("2010-04", "M"))
    assert early.value is None
    assert "first published in 2010-05, after 2010-04" in early.reason


@pytest.mark.parametrize(
    ("period", "rule", "reason"),
    [
        ("2012Q3", "plus_3_months", "the edition of 2013-02 is not out yet"),
        ("2011Q1", "plus_24_months", "the edition of 2013-03 is not out yet"),
        ("2012Q4", "earliest", "not published yet"),
        ("2009Q2", "earliest", "already in the first edition"),
    ],
)
def test_reasons(book: BookMaker, period: str, rule: Rule, reason: str) -> None:
    outcome = book("USA.gdp", "level", None).find(pd.Period(period, "Q"), rule, "USA.GDP", NEWEST)
    assert outcome.value is None
    assert reason in outcome.reason


def test_a_change_of_definition_is_refused(book: BookMaker) -> None:
    prices = book("USA.cpi", "index", None)
    outcome = prices.find(pd.Period("2010-07", "M"), MAIN_RULE, "GBR.RPI", NEWEST)
    assert outcome.value is None
    assert outcome.reason == "the edition of 2010-11 measures USA.CPI, not GBR.RPI"


def test_an_uncollected_month_is_never_an_outcome(book: BookMaker) -> None:
    gap = pd.Period("2010-10", "M")
    prices = book("USA.cpi", "index", lambda x, month: x.mask(x.index == gap))
    assert prices.find(gap, MAIN_RULE, "USA.CPI", NEWEST).reason == "it was never collected"
    later = prices.find(gap + 12, MAIN_RULE, "USA.CPI", NEWEST)
    assert later.value is None
    assert later.reason == "it is a change from 2010-10, which was never collected"
    assert prices.find(gap + 1, MAIN_RULE, "USA.CPI", NEWEST).value is not None


def test_a_figure_that_was_withdrawn_is_not_guessed(book: BookMaker) -> None:
    def withdraw(x: pd.Series, month: pd.Period) -> pd.Series:
        return x[:-9] if month == pd.Period("2010-11", "M") else x

    rates = book("USA.unemployment", "rate", withdraw)
    outcome = rates.find(pd.Period("2010-07", "M"), MAIN_RULE, "USA.UNEMP", NEWEST)
    assert outcome.reason == "the edition of 2010-11 no longer holds it"


def test_a_target_without_editions_is_refused() -> None:
    with pytest.raises(NoVintageError, match="No edition"):
        OutcomeBook("USA.gdp", "level", {})
