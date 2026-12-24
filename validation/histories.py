"""Generated publishing histories, to test that later editions never change an earlier forecast.

Each history has a few editions known on the forecast date, and two versions of what came later. In
one, the later editions stay as they are. In the other they are removed, replaced or multiplied.
"""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd

from macrotelos.core.periods import Frequency, Measure, cutoff, month_end
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.information import information_set
from macrotelos.data.licence import LicenceBook
from macrotelos.data.records import Vintage
from macrotelos.data.store import Store
from macrotelos.forecasting.engine import Models, make_forecasts
from macrotelos.forecasting.records import Forecast
from tests.conftest import artifact, make_vintage

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
ORIGIN = pd.Period("2010-06", "M")
DAY = month_end(ORIGIN.year, ORIGIN.month)
CHANGES = ("removed", "replaced", "multiplied")


@dataclass(frozen=True)
class Shape:
    """One series: its first period, and how many months its newest figure trails its edition."""

    code: str
    frequency: Frequency
    first: str
    delay: int


# Just long enough for 40 past errors at the longest horizon.
SHORT: dict[Measure, Shape] = {
    "level": Shape("Q.B1GQ_Q", "Q", "1988Q1", 2),
    "index": Shape("M.CP", "M", "1999-10", 2),
    "rate": Shape("M.UNEMP", "M", "2001-01", 1),
}


@dataclass(frozen=True)
class History:
    """Editions up to the forecast date, and two different versions of what came afterwards."""

    seed: tuple[int, ...]
    before: int
    after: tuple[int, ...]
    change: str


def draw_history(*seed: int) -> History:
    """Draw a history. The same numbers always give the same one."""
    random = np.random.default_rng(seed)
    after = random.choice(np.arange(1, 31), size=random.integers(1, 4), replace=False)
    change = CHANGES[random.integers(len(CHANGES))]
    return History(seed, int(random.integers(0, 3)), tuple(after.tolist()), change)


def edition(
    catalogue: Catalogue,
    measure: Measure,
    month: pd.Period,
    seed: tuple[int, ...],
    shapes: dict[Measure, Shape],
) -> Vintage:
    """Make one edition. Its history is shared with the others, plus revisions of its own."""
    shape = shapes[measure]
    last = (month - shape.delay + 1).asfreq(shape.frequency) - 1
    periods = pd.period_range(shape.first, last, freq=shape.frequency)
    shared = np.random.default_rng(seed).normal(0, 1, 400)[: len(periods)]
    revision = np.random.default_rng([*seed, month.ordinal]).normal(0, 0.2, len(periods))
    steps = shared + revision
    if measure == "rate":
        figures = 30 + np.cumsum(steps) / 10
    else:
        figures = 100 * np.exp(np.cumsum(0.003 + steps / 200))
    spec = catalogue.series_spec(f"synthetic.oecd.stes_rev.USA.{shape.code}")
    return make_vintage(spec, month_end(month.year, month.month), pd.Series(figures, index=periods))


def both_ways(
    history: History, catalogue: Catalogue, shapes: dict[Measure, Shape]
) -> tuple[list[Vintage], list[Vintage]]:
    """Return the editions with and without the change to everything after the forecast date."""
    known: list[Vintage] = []
    later: list[Vintage] = []
    altered: list[Vintage] = []
    for measure in shapes:

        def make(months: int, seed: tuple[int, ...], measure: Measure = measure) -> Vintage:
            return edition(catalogue, measure, ORIGIN + months, seed, shapes)

        known += [make(-i, history.seed) for i in range(history.before + 1)]
        real = [make(i, history.seed) for i in history.after]
        later += real
        if history.change == "replaced":
            altered += [make(i, (0, *history.seed)) for i in history.after]
        elif history.change == "multiplied":
            altered += [replace(v, values=v.values * 1000) for v in real]
    return known + later, known + altered


def forecasts_from(
    vintages: list[Vintage],
    catalogue: Catalogue,
    licences: LicenceBook,
    models: Models,
    day: date = DAY,
) -> list[Forecast]:
    """Store the editions, then forecast from what was known on `day`."""
    with Store(":memory:", licences) as store:
        store.append([artifact()], catalogue.series, vintages, [])
        known = information_set(store, catalogue, licences, cutoff(day))
        return make_forecasts(known, catalogue, NOW, models)


def made_and_changed(
    history: History,
    catalogue: Catalogue,
    licences: LicenceBook,
    models: Models,
    shapes: dict[Measure, Shape] = SHORT,
) -> tuple[int, int]:
    """Count the forecasts made, and those that differ in any field after the change."""
    one, other = (
        forecasts_from(vintages, catalogue, licences, models)
        for vintages in both_ways(history, catalogue, shapes)
    )
    # A fingerprint covers every field, with each number written out in full.
    changed = sum(a.fingerprint != b.fingerprint for a, b in zip(one, other, strict=True))
    return sum(f.status == "made" for f in one), changed
