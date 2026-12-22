"""Failed estimates, planted at known dates. The record must name exactly those dates.

A forecast is made only if its own fit works. A past date whose fit fails keeps the parameters from
the latest fit that worked. The rule is written out again here, plainly and separately.
"""

from collections.abc import Collection
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Measure
from macrotelos.data.catalogue import Catalogue
from macrotelos.data.licence import LicenceBook
from macrotelos.data.synthetic import synthetic_catalogue
from macrotelos.econometrics import estimation
from macrotelos.econometrics.airline import AirlineFits
from macrotelos.econometrics.arma import ArmaFits
from macrotelos.econometrics.autoregression import AutoregressionFits
from macrotelos.econometrics.damped_trend import DampedTrendFits
from macrotelos.econometrics.estimation import Fitted, NotConvergedError, Problem, Surface
from macrotelos.econometrics.search import Floats
from macrotelos.forecasting.estimated import Airline, Arma, DampedTrend, Estimated
from macrotelos.forecasting.models import (
    FEWEST_ERRORS,
    Model,
    first_error_position,
    past_errors,
    predict,
)
from macrotelos.forecasting.records import ForecastStore
from macrotelos.forecasting.sample import Sample
from tests.unit.test_estimated import (
    Build,
    every_model,
    lost_at_the_start,
    make_sample,
    plain,
)
from validation.histories import SHORT, draw_history, edition, forecasts_from

REASON = "estimation did not converge after the declared retry"


def plant(monkeypatch: pytest.MonkeyPatch, model: Estimated, failing: Collection[int]) -> None:
    """Make the fit fail at these positions in the sample."""
    lost = lost_at_the_start(model)
    for kind in (AirlineFits, ArmaFits, AutoregressionFits, DampedTrendFits):
        real = kind.fit

        def fit(self: object, end: int, real: object = real) -> Fitted:
            if end + lost in failing:
                raise NotConvergedError
            return real(self, end)  # type: ignore[operator, no-any-return]

        monkeypatch.setattr(kind, "fit", fit)


def what_should_happen(
    failing: Collection[int], start: int, last: int, every: int
) -> dict[int, int | None]:
    """For each past position, say which fit supplies its parameters, or None if there is none."""
    scheduled = [p for p in range(last + 1) if (last - p) % every == 0]
    begin = max(p for p in scheduled if p <= start)
    working = [p for p in scheduled if p >= begin and p not in failing]
    return {p: max((q for q in working if q <= p), default=None) for p in range(start, last)}


def names(sample: Sample, positions: Collection[int]) -> tuple[str, ...]:
    return tuple(str(sample.first + p) for p in sorted(positions))


@every_model
@pytest.mark.parametrize("every", [1, 3, 12])
@pytest.mark.parametrize("seed", [1, 2])
def test_the_record_equals_the_planted_failures_exactly(
    build: Build, every: int, seed: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = build(every)
    sample = make_sample(model.measure)
    start, last = first_error_position(model.measure), len(sample) - 1
    random = np.random.default_rng([506, seed, every])
    scheduled = [p for p in range(start, last) if (last - p) % every == 0]
    count = max(1, len(scheduled) // 4)
    failing = {int(p) for p in random.choice(scheduled, size=count, replace=False)}
    healthy = predict(model, sample, 1)

    plant(monkeypatch, model, failing)
    source = what_should_happen(failing, start, last, every)
    made = model.forecasts(sample, [1, 5], since=start)
    for row, step in enumerate((1, 5)):
        # Only dates whose outcome is known by the forecast date give an error for this step.
        dates = [p for p in source if p <= last - step]
        due = {p: max(q for q in range(p + 1) if (last - q) % every == 0) for p in dates}
        prediction = predict(model, sample, step)
        notes = prediction.notes
        assert notes is not None
        assert notes.refits_failed == names(sample, [p for p in failing if p <= last - step])
        assert notes.carried == names(
            sample, [p for p in dates if source[p] is not None and source[p] != due[p]]
        )
        assert notes.unfitted == names(sample, [p for p in dates if source[p] is None])
        assert prediction.errors_used == len(dates) - len(notes.unfitted)
        assert len(past_errors(made.values[row], sample, step)) == prediction.errors_used
        # Failures in the past never touch the forecast itself.
        assert prediction.distribution.centre == made.values[row, -1]
    assert predict(model, sample, 1).distribution.centre == healthy.distribution.centre


@every_model
def test_a_failed_date_uses_the_latest_parameters_that_worked_brought_up_to_date(
    build: Build, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = build(1)
    sample = make_sample(model.measure)
    start = first_error_position(model.measure)
    failing = {start, start + 1, start + 9, start + 14, start + 15, start + 16}
    expected = {
        p: plain(model, sample.figures[: p + 1], [3], fitted_on=used + 1)[0]
        for p, used in what_should_happen(failing, start, len(sample) - 1, 1).items()
        if used is not None and (p in failing or p == start + 17)
    }
    assert len(expected) == 5
    plant(monkeypatch, model, failing)
    values = model.forecasts(sample, [3], since=start).values[0]
    assert np.isnan(values[[start, start + 1]]).all()
    for position, value in expected.items():
        assert values[position] == pytest.approx(value, abs=1e-9)


@every_model
@pytest.mark.parametrize("every", [1, 12])
def test_a_failure_at_the_forecast_date_gives_no_forecast(
    build: Build, every: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It must never fall back on older parameters, which would be a different method."""
    model = build(every)
    sample = make_sample(model.measure)
    plant(monkeypatch, model, {len(sample) - 1})
    with pytest.raises(CannotForecastError, match=REASON):
        predict(model, sample, 1)


def test_too_many_early_failures_leave_too_few_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    sample = make_sample("level")
    start, last = first_error_position("level"), len(sample) - 1
    spare = last - start - FEWEST_ERRORS
    plant(monkeypatch, Arma(), range(start, start + spare))
    assert predict(Arma(), sample, 1).errors_used == FEWEST_ERRORS
    plant(monkeypatch, Arma(), range(start, start + spare + 1))
    with pytest.raises(CannotForecastError, match="only 39 past errors"):
        predict(Arma(), sample, 1)


def test_every_retry_is_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse the first answer at every fifth fit. The retry then works, and is recorded."""
    sample = make_sample("level")
    start, last = first_error_position("level"), len(sample) - 1
    real, calls = estimation.check, {"fits": 0, "again": 0}

    def fussy(problem: Problem, surface: Surface, x: Floats, explored: object) -> list[str]:
        if calls["again"]:
            calls["again"] = 0
            return real(problem, surface, x, explored)  # type: ignore[arg-type]
        calls["fits"] += 1
        calls["again"] = int(calls["fits"] % 5 == 0)
        return ["nearby"] * calls["again"]

    monkeypatch.setattr(estimation, "check", fussy)
    notes = predict(Arma(), sample, 1).notes
    assert notes is not None
    assert notes.refits == last - start
    assert notes.refits_retried == (last - start) // 5
    assert notes.refits_failed == notes.carried == ()


def test_planned_forecasts_are_all_accounted_for_in_the_file(
    catalogue: Catalogue, licences: LicenceBook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prices fail at two past months. Unemployment fails on the forecast date itself."""
    made_up = synthetic_catalogue(catalogue)
    month = pd.Period("2010-06", "M")
    editions = {m: edition(made_up, m, month, draw_history(507).seed, SHORT) for m in SHORT}
    months = pd.PeriodIndex(editions["index"].values.index)
    planted = {int(np.flatnonzero(months == p)[0]) for p in ("2006-03", "2007-08")}
    plant(monkeypatch, Airline(), planted)
    real, final = DampedTrendFits.fit, len(editions["rate"].values) - 1

    def fails_last(self: DampedTrendFits, end: int) -> Fitted:
        if end == final:
            raise NotConvergedError
        return real(self, end)

    monkeypatch.setattr(DampedTrendFits, "fit", fails_last)
    models: dict[Measure, tuple[Model, ...]] = {
        "level": (),
        "index": (Airline(),),
        "rate": (DampedTrend(),),
    }
    planned = forecasts_from(list(editions.values()), made_up, licences, models)
    with ForecastStore(tmp_path / "forecasts.duckdb") as store:
        assert store.append(planned) == len(planned) == 2 * (5 + 5)
        stored = {f.key: f for f in store.read()}
    usa = [f for f in stored.values() if f.target.startswith("USA")]
    prices = [f for f in usa if f.model == "airline"]
    jobless = [f for f in usa if f.model == "damped_trend"]
    assert [f.status for f in prices] == ["made"] * 5
    for f in prices:
        # The newest price is for April 2010, so an error for this step ends that much earlier.
        latest = pd.Period("2010-04", "M") - (f.steps or 0)
        expected = [p for p in ("2006-03", "2007-08") if pd.Period(p, "M") <= latest]
        assert f.refits_failed == f.carried == " ".join(expected)
        assert f.unfitted == ""
    assert [(f.status, f.reason) for f in jobless] == [("not_made", REASON)] * 5
    assert all(f.centre is None and f.parameters is None for f in jobless)
    # Nothing is known about the UK in this world. Made, failed and not run add up to planned.
    not_run = [f for f in stored.values() if f.target.startswith("GBR")]
    assert all(f.reason.startswith("Nothing is stored") for f in not_run)
    assert len(prices) + len(jobless) + len(not_run) == len(planned)
    assert {f.origin for f in planned} == {date(2010, 6, 30)}
