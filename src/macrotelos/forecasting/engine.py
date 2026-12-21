"""Turn what was known on one date into stored forecasts.

This module cannot load outcomes, and neither can the models it runs. The import rules in
`pyproject.toml` enforce that, so a forecast is always finished before anything could score it.
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from macrotelos.core.errors import CannotForecastError, LookAheadError, NoVintageError
from macrotelos.core.periods import Frequency, Measure, cutoff
from macrotelos.data.catalogue import Catalogue, TargetSpec
from macrotelos.data.information import InformationSet, SeriesView
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.distributions import FEWEST_DF, LEVELS, MOST_DF
from macrotelos.forecasting.models import FEWEST_ERRORS, FIGURES_BEFORE_ERRORS, Model, predict
from macrotelos.forecasting.origins import HORIZONS, is_origin, kind_of, plan
from macrotelos.forecasting.records import EVIDENCE, Forecast
from macrotelos.forecasting.sample import UNITS, Sample

# One OECD edition (October 2011) starts US and UK output in 1955 instead of 1960. Starting every
# sample here keeps that accident out of the results.
HISTORY_FROM = 1960


def make_forecasts(
    known: InformationSet,
    catalogue: Catalogue,
    made_at: datetime,
    models: dict[Measure, tuple[Model, ...]] | None = None,
) -> list[Forecast]:
    """Forecast every target from the moment `known` describes, which must end a month.

    Each planned forecast is returned, including those that could not be made, with the reason.
    GDP is forecast at the end of a quarter only.
    """
    origin = known.as_of.date()
    if known.as_of != cutoff(origin) or not is_origin(origin, "M"):
        raise ValueError(f"{known.as_of} is not the end of a month")
    code = code_fingerprint()
    made: list[Forecast] = []
    for target in catalogue.targets:
        frequency, measure = kind_of_target(catalogue, target)
        if not is_origin(origin, frequency):
            continue
        for model in (models or BENCHMARKS)[measure]:
            for horizon in HORIZONS[frequency]:
                common: dict[str, Any] = {
                    "evidence": EVIDENCE,
                    "target": target.id,
                    "model": model.name,
                    "model_version": model.version,
                    "origin": origin,
                    "horizon": horizon,
                    "kind": kind_of(horizon),
                    "period": str(pd.Period(origin, freq=frequency) + horizon),
                    "settings": _settings(model, measure),
                    "unit": UNITS[measure],
                    "code_sha256": code,
                    "made_at": made_at,
                }
                try:
                    details = _forecast(known, target.id, measure, model, horizon)
                except (NoVintageError, CannotForecastError) as problem:
                    made.append(Forecast(**common, status="not_made", reason=str(problem)))
                else:
                    made.append(Forecast(**common, status="made", reason="", **details))
    return made


def kind_of_target(catalogue: Catalogue, target: TargetSpec) -> tuple[Frequency, Measure]:
    """Return how often a target is published and what its figures measure."""
    spec = catalogue.series_spec(target.segments[0].series)
    return spec.frequency, spec.measure


def sample_from(view: SeriesView, measure: Measure, as_of: datetime) -> Sample:
    """Copy one edition into the plain form that models receive, after checking its dates."""
    if view.evidence != "vintage":
        raise LookAheadError(
            f"{view.target} was cut back using an assumed release date. Forecasts are labelled as "
            "made from real editions, so it cannot be used"
        )
    if view.vintage.known_from > as_of:
        raise LookAheadError(
            f"{view.target}, edition {view.vintage.vintage_id}, was not known on {as_of.date()}"
        )
    values = view.values
    values = values[pd.PeriodIndex(values.index).year >= HISTORY_FROM]
    if values.isna().all():
        raise CannotForecastError("the edition holds no figures")
    kept = values.loc[values.first_valid_index() : values.last_valid_index()]
    periods = pd.PeriodIndex(kept.index)
    if (np.diff(periods.asi8) != 1).any():
        raise ValueError(f"{view.target} has a period with no row")
    return Sample(measure, periods[0], kept.to_numpy(dtype=np.float64))


def code_fingerprint() -> str:
    """Hash the forecasting source files, so that a record shows which code made it."""
    files = sorted(Path(__file__).parent.glob("*.py"))
    parts = [f"{f.name}:{hashlib.sha256(f.read_bytes()).hexdigest()}" for f in files]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _forecast(
    known: InformationSet, target: str, measure: Measure, model: Model, horizon: int
) -> dict[str, Any]:
    view = known.series(target)
    sample = sample_from(view, measure, known.as_of)
    task = plan(known.as_of.date(), sample.last, horizon)
    prediction = predict(model, sample, task.steps)
    distribution = prediction.distribution
    bounds = {level: distribution.interval(level) for level in LEVELS}
    return {
        "steps": task.steps,
        "centre": distribution.centre,
        "scale": distribution.scale,
        "df": distribution.df,
        **{f"lower_{level}": low for level, (low, _) in bounds.items()},
        **{f"upper_{level}": high for level, (_, high) in bounds.items()},
        "errors_used": prediction.errors_used,
        "bridged": prediction.bridged,
        "sample_first": str(sample.first),
        "sample_last": str(sample.last),
        "sample_figures": int(np.count_nonzero(~np.isnan(sample.figures))),
        "series_id": view.vintage.series_id,
        "vintage_id": view.vintage.vintage_id,
        "known_from": view.vintage.known_from,
        "definition_id": view.vintage.definition_id,
        "data_sha256": view.vintage.content_sha256,
        "credit": view.attribution,
    }


def _settings(model: Model, measure: Measure) -> str:
    """Write down every choice that affects the numbers."""
    choices = {
        "model": dict(model.settings),
        "history_from": HISTORY_FROM,
        "window": "expanding",
        "interval": f"student_t, df {FEWEST_DF} to {MOST_DF}, errors within the edition",
        "figures_before_errors": FIGURES_BEFORE_ERRORS[measure],
        "fewest_errors": FEWEST_ERRORS,
        "uncollected_period": "midpoint of neighbours, as an input only",
    }
    return json.dumps(choices, sort_keys=True)
