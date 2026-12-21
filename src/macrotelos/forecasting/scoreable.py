"""Which stored forecasts can be scored, and why the others cannot.

This counts. It never compares a forecast with its outcome. Accuracy is measured only after the
experiment's settings have been committed.
"""

from collections.abc import Iterable, Mapping

import pandas as pd

from macrotelos.core.periods import Frequency
from macrotelos.forecasting.origins import HORIZONS
from macrotelos.forecasting.outcomes import RULES, OutcomeBook, Rule
from macrotelos.forecasting.records import Forecast

# Set by the period a forecast is about, not by when it was made. They are never pooled.
FIRST_YEAR = 2005
ERAS = {"2005-2019": (FIRST_YEAR, 2019), "2020-2021": (2020, 2021), "2022 on": (2022, 9999)}


def era_of(period: pd.Period) -> str:
    """Name the era a period belongs to."""
    for name, (first, last) in ERAS.items():
        if first <= period.year <= last:
            return name
    raise ValueError(f"{period} is before {FIRST_YEAR}, where evaluation starts")


def list_scoreable(
    forecasts: Iterable[Forecast],
    books: Mapping[str, OutcomeBook],
    reference: pd.Period,
    rules: tuple[Rule, ...] = RULES,
) -> pd.DataFrame:
    """Return one row per forecast and outcome rule, with a reason wherever it cannot be scored.

    Every period from 2005 to `reference` must have a forecast at every horizon. One that was never
    stored is listed as such, so that a gap cannot go unnoticed.
    """
    stored = {(f.target, f.model, f.horizon, f.period): f for f in forecasts}
    groups = {(f.target, f.model): f for f in stored.values()}
    rows = []
    for (target, model), example in sorted(groups.items()):
        frequency: Frequency = "Q" if "Q" in example.period else "M"
        start = pd.Period(f"{FIRST_YEAR}-01", "M").asfreq(frequency)
        for horizon in HORIZONS[frequency]:
            for period in pd.period_range(start, reference.asfreq(frequency)):
                forecast = stored.get((target, model, horizon, str(period)))
                for rule in rules:
                    reason = _why_not(forecast, books[target], period, rule, reference)
                    rows.append((target, model, horizon, str(period), era_of(period), rule, reason))
    columns = ["target", "model", "horizon", "period", "era", "rule", "reason"]
    table = pd.DataFrame(rows, columns=columns)
    return table.assign(scoreable=table["reason"] == "")


def _why_not(
    forecast: Forecast | None,
    book: OutcomeBook,
    period: pd.Period,
    rule: Rule,
    reference: pd.Period,
) -> str:
    if forecast is None:
        return "no forecast was stored"
    if forecast.status == "not_made" or forecast.definition_id is None:
        return f"no forecast: {forecast.reason}"
    outcome = book.find(period, rule, forecast.definition_id, reference)
    return f"no outcome: {outcome.reason}" if outcome.value is None else ""
