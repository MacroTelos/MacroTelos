"""Turn what was known on one date into stored forecasts.

This module cannot load outcomes, and neither can the models it runs. The import rules in
`pyproject.toml` enforce that, so a forecast is always finished before anything could score it.
"""

import hashlib
import json
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from itertools import repeat
from multiprocessing import get_context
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
from macrotelos.forecasting.estimated import ESTIMATED
from macrotelos.forecasting.models import (
    FEWEST_ERRORS,
    FIGURES_BEFORE_ERRORS,
    FitNotes,
    Model,
    Prediction,
    predict_each,
)
from macrotelos.forecasting.origins import HORIZONS, is_origin, kind_of, plan
from macrotelos.forecasting.records import EVIDENCE, Forecast
from macrotelos.forecasting.sample import UNITS, Sample

# One OECD edition (October 2011) starts US and UK output in 1955 instead of 1960. Starting every
# sample here keeps that accident out of the results.
HISTORY_FROM = 1960

Models = Mapping[Measure, tuple[Model, ...]]
MODELS: Models = {measure: (*BENCHMARKS[measure], *ESTIMATED[measure]) for measure in BENCHMARKS}

# Why a forecast could not be made. The text is stored in its place.
Problem = NoVintageError | CannotForecastError


def make_forecasts(
    known: InformationSet,
    catalogue: Catalogue,
    made_at: datetime,
    models: Models = MODELS,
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
        source = _read(known, target.id, frequency, measure)
        for model in models[measure]:
            results = _run(model, source)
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
                result = results[horizon]
                if isinstance(result, dict):
                    made.append(Forecast(**common, status="made", reason="", **result))
                else:
                    made.append(Forecast(**common, status="not_made", reason=str(result)))
    return made


def make_for_dates(
    known: Sequence[InformationSet],
    catalogue: Catalogue,
    made_at: datetime,
    models: Models = MODELS,
    workers: int = 1,
) -> Iterator[list[Forecast]]:
    """Yield the forecasts of each date in order, using several processes if asked.

    Each date is worked out alone, so the number of processes cannot change a figure.
    """
    if min(workers, len(known)) <= 1:
        for one in known:
            yield make_forecasts(one, catalogue, made_at, models)
        return
    # Starting afresh, not copying this process, behaves the same on every system.
    with ProcessPoolExecutor(min(workers, len(known)), get_context("spawn")) as pool:
        yield from pool.map(
            make_forecasts, known, repeat(catalogue), repeat(made_at), repeat(models)
        )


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
    """Hash every source file that affects a forecast, so a record shows which code made it."""
    package = Path(__file__).parent.parent
    files = [*package.glob("econometrics/*.py"), *package.glob("forecasting/*.py")]
    parts = [
        f"{f.parent.name}/{f.name}:{hashlib.sha256(f.read_bytes()).hexdigest()}"
        for f in sorted(files)
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


@dataclass(frozen=True)
class _Source:
    """One target's edition, ready for a model, with the number of steps for each horizon."""

    view: SeriesView
    sample: Sample
    steps: dict[int, int | CannotForecastError]


def _read(
    known: InformationSet, target: str, frequency: Frequency, measure: Measure
) -> _Source | dict[int, Problem]:
    """Load what was known about a target. If that fails, every horizon gets the same reason."""
    try:
        view = known.series(target)
        sample = sample_from(view, measure, known.as_of)
    except (NoVintageError, CannotForecastError) as problem:
        return dict.fromkeys(HORIZONS[frequency], problem)
    steps: dict[int, int | CannotForecastError] = {}
    for horizon in HORIZONS[frequency]:
        try:
            steps[horizon] = plan(known.as_of.date(), sample.last, horizon).steps
        except CannotForecastError as problem:
            steps[horizon] = problem
    return _Source(view, sample, steps)


def _run(
    model: Model, source: _Source | dict[int, Problem]
) -> Mapping[int, dict[str, Any] | Problem]:
    """Forecast every horizon with one call to the model."""
    if not isinstance(source, _Source):
        return source
    ahead = sorted({n for n in source.steps.values() if isinstance(n, int)})
    predictions = predict_each(model, source.sample, ahead) if ahead else {}
    results: dict[int, dict[str, Any] | Problem] = {}
    for horizon, steps in source.steps.items():
        result = predictions[steps] if isinstance(steps, int) else steps
        if isinstance(result, Prediction) and isinstance(steps, int):
            results[horizon] = _details(source, steps, result)
        elif isinstance(result, CannotForecastError):
            results[horizon] = result
    return results


def _details(source: _Source, steps: int, prediction: Prediction) -> dict[str, Any]:
    view, sample, distribution = source.view, source.sample, prediction.distribution
    bounds = {level: distribution.interval(level) for level in LEVELS}
    return {
        "steps": steps,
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
        **_fit_details(prediction.notes),
    }


def _fit_details(notes: FitNotes | None) -> dict[str, Any]:
    if notes is None:
        return {}
    return {
        "software": notes.own.software,
        "parameters": json.dumps(notes.own.parameters),
        "at_limit": notes.own.at_limit,
        "weakly_identified": notes.own.weakly_identified,
        "library_shortfall": notes.own.library_shortfall,
        "retried": notes.own.retried,
        "refits": notes.refits,
        "refits_retried": notes.refits_retried,
        "refits_failed": " ".join(notes.refits_failed),
        "carried": " ".join(notes.carried),
        "unfitted": " ".join(notes.unfitted),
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
