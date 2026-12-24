"""Samples, benchmarks and intervals, checked against slower and plainer calculations."""

import math
from collections.abc import Callable, Sequence
from statistics import fmean

import numpy as np
import pandas as pd
import pytest
from scipy import optimize, stats

from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Measure
from macrotelos.forecasting.benchmarks import (
    BENCHMARKS,
    BaseEffect,
    HistoricalMean,
    NoChange,
    RollingMean,
)
from macrotelos.forecasting.distributions import StudentT, fit_student_t
from macrotelos.forecasting.models import (
    History,
    Model,
    OwnFit,
    PastFits,
    Prediction,
    past_errors,
    predict,
    predict_each,
)
from macrotelos.forecasting.sample import Floats, Sample, bridged, in_target_units, lagged

ALL = [(measure, model) for measure, models in BENCHMARKS.items() for model in models]
NAMES = [f"{measure}-{model.name}" for measure, model in ALL]


def errors_of(model: Model, sample: Sample, steps: int) -> Floats:
    return past_errors(model.forecasts(sample, [steps]).values[0], sample, steps)


def make_sample(measure: Measure, length: int = 170, seed: int = 1) -> Sample:
    noise = np.random.default_rng([seed, length]).normal(0, 1, length)
    if measure == "level":
        return Sample(
            measure, pd.Period("1960Q1", "Q"), 1e5 * np.exp(np.cumsum(0.005 + noise / 99))
        )
    first = pd.Period("1990-04", "M")
    if measure == "rate":
        return Sample(measure, first, 20 + np.cumsum(noise / 9))
    season = np.sin(np.arange(length) * 2 * np.pi / 12) / 200
    return Sample(measure, first, np.exp(np.cumsum(0.002 + season + noise / 400)))


# The same methods again, written as their definitions read. Plain lists, one date at a time.


def plain_target(measure: Measure, x: list[float], i: int) -> float:
    if measure == "rate":
        return x[i]
    over = 1 if measure == "level" else 12
    return 100 * (math.log(x[i]) - math.log(x[i - over]))


def plain_no_change(measure: Measure) -> Callable[[list[float], int], float]:
    return lambda x, steps: plain_target(measure, x, len(x) - 1)


def plain_mean(quarters: int | None) -> Callable[[list[float], int], float]:
    def method(x: list[float], steps: int) -> float:
        growth = [plain_target("level", x, i) for i in range(1, len(x))]
        return fmean(growth if quarters is None else growth[-quarters:])

    return method


def plain_base_effect(x: list[float], steps: int) -> float:
    """Extend the index month by month, then take the 12-month change of the result."""
    logs = [math.log(v) for v in x]
    for _ in range(steps):
        month = len(logs)
        past = [i for i in range(month - 12, 0, -12) if i < len(x)][:5]
        if len(past) < 5:  # more than a year ahead: the month a year back is itself a forecast
            past = [i for i in range(month - 24, 0, -12) if i < len(x)][:5]
        logs.append(logs[-1] + fmean(logs[i] - logs[i - 1] for i in past))
    return 100 * (logs[-1] - logs[-13])


PLAIN: dict[str, Callable[[list[float], int], float]] = {
    "level-rolling_mean": plain_mean(40),
    "level-historical_mean": plain_mean(None),
    "level-no_change": plain_no_change("level"),
    "index-base_effect": plain_base_effect,
    "index-no_change": plain_no_change("index"),
    "rate-no_change": plain_no_change("rate"),
}


@pytest.mark.parametrize("steps", [1, 2, 5, 11, 12, 13, 16])
@pytest.mark.parametrize(("measure", "model"), ALL, ids=NAMES)
def test_benchmarks_match_a_plain_calculation(measure: Measure, model: Model, steps: int) -> None:
    sample = make_sample(measure)
    x = sample.figures.tolist()
    plain = PLAIN[f"{measure}-{model.name}"]
    assert predict(model, sample, steps).distribution.centre == pytest.approx(
        plain(x, steps), abs=1e-10
    )
    before = {"level": 40, "index": 71, "rate": 59}[measure]
    expected = [
        plain_target(measure, x, i + steps) - plain(x[: i + 1], steps)
        for i in range(before, len(x) - steps)
    ]
    assert errors_of(model, sample, steps) == pytest.approx(expected, abs=1e-10)


def uses_only_the_past(model: Model, sample: Sample, steps: int) -> bool:
    """Cut the sample at every date. The forecast from that date must not move."""
    whole = model.forecasts(sample, [steps]).values[0]
    for end in range(80, len(sample)):
        cut = Sample(sample.measure, sample.first, sample.figures[:end])
        if not np.isclose(
            model.forecasts(cut, [steps]).values[0, -1], whole[end - 1], rtol=0, atol=1e-11
        ):
            return False
    return True


class Peeking(NoChange):
    """A dishonest method: it quietly uses the next figure."""

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        return History(np.roll(super().forecasts(sample, steps).values, -1, axis=1))


@pytest.mark.parametrize("steps", [1, 5, 14])
@pytest.mark.parametrize(("measure", "model"), ALL, ids=NAMES)
def test_past_forecasts_use_only_the_past(measure: Measure, model: Model, steps: int) -> None:
    assert uses_only_the_past(model, make_sample(measure), steps)


def test_a_method_that_peeks_is_caught() -> None:
    assert not uses_only_the_past(Peeking(), make_sample("rate"), 1)


def test_no_two_benchmarks_for_a_target_are_the_same() -> None:
    for measure, models in BENCHMARKS.items():
        made = [m.forecasts(make_sample(measure), [5]).values[0, 80:] for m in models]
        for i, one in enumerate(made):
            for other in made[i + 1 :]:
                assert (np.abs(one - other) > 1e-6).all()


def test_why_two_familiar_benchmarks_are_left_out() -> None:
    """They are the others under a new name, as the module says."""
    logs = np.log(make_sample("level").figures)
    drift = 100 * (logs[-1] - logs[0]) / (len(logs) - 1)
    assert HistoricalMean().forecasts(make_sample("level"), [4]).values[0, -1] == pytest.approx(
        drift
    )
    prices = make_sample("index")
    longer = np.log(prices.figures).tolist()
    for _ in range(14):
        longer.append(longer[-1] + longer[-12] - longer[-13])
    seasonal = 100 * (longer[-1] - longer[-13])
    assert NoChange().forecasts(prices, [14]).values[0, -1] == pytest.approx(seasonal)


def test_a_method_refuses_the_wrong_kind_of_figures() -> None:
    with pytest.raises(ValueError, match="'index', not 'rate'"):
        BaseEffect().forecasts(make_sample("rate"), [1])
    with pytest.raises(ValueError, match="'level', not 'index'"):
        RollingMean().forecasts(make_sample("index"), [1])


def test_impossible_settings_are_refused() -> None:
    with pytest.raises(ValueError, match="at least one quarter"):
        RollingMean(quarters=0)
    with pytest.raises(ValueError, match="at least one year"):
        BaseEffect(years=0)
    with pytest.raises(ValueError, match="at least one step"):
        predict(NoChange(), make_sample("rate"), 0)


# Samples


def test_a_sample_is_a_sealed_copy() -> None:
    whole = np.arange(1.0, 11.0)
    sample = Sample("rate", pd.Period("2000-01", "M"), whole[:5])
    assert sample.figures.base is None  # no way back to the longer array
    assert str(sample.last) == "2000-05"
    whole[0] = 99
    assert sample.figures[0] == 1
    with pytest.raises(ValueError, match="read-only"):
        sample.figures[0] = 5


@pytest.mark.parametrize(
    ("measure", "figures", "message"),
    [
        ("rate", [], "begin and end"),
        ("rate", [np.nan, 1.0], "begin and end"),
        ("rate", [1.0, np.nan], "begin and end"),
        ("rate", [1.0, np.inf, 1.0], "infinite"),
        ("level", [1.0, 0.0, 1.0], "above zero"),
        ("index", [1.0, -0.2, 1.0], "above zero"),
    ],
)
def test_bad_samples_are_refused(measure: Measure, figures: list[float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Sample(measure, pd.Period("2000-01", "M"), np.array(figures))


def test_units() -> None:
    level = Sample("level", pd.Period("2000Q1", "Q"), np.array([100.0, 101.0, 99.0]))
    expected = [np.nan, 100 * math.log(1.01), 100 * math.log(99 / 101)]
    assert in_target_units(level) == pytest.approx(expected, nan_ok=True)
    index = Sample("index", pd.Period("2000-01", "M"), np.linspace(100, 103, 13))
    assert np.isnan(in_target_units(index)[:12]).all()
    assert in_target_units(index)[12] == pytest.approx(100 * math.log(1.03))
    with pytest.raises(ValueError, match="read the future"):
        lagged(index.figures, -1)
    assert np.isnan(lagged(index.figures, 13)).all()


def test_an_uncollected_month_is_an_input_only() -> None:
    whole = make_sample("index")
    figures = np.array(whole.figures)
    gap = len(figures) - 12 + 4  # a year before the period four steps ahead, less one
    figures[gap] = np.nan
    sample = Sample("index", whole.first, figures)
    filled = bridged(sample).figures[gap]
    assert math.log(filled) == pytest.approx(
        (math.log(figures[gap - 1]) + math.log(figures[gap + 1])) / 2
    )
    # It is needed only when it is the month the change is measured from.
    assert predict(NoChange(), sample, 1).bridged is False
    assert predict(BaseEffect(), sample, 5).bridged is True
    assert predict(BaseEffect(), sample, 4).bridged is False
    # It never becomes a past error, as an outcome or as an input.
    assert len(errors_of(NoChange(), sample, 1)) == len(errors_of(NoChange(), whole, 1)) - 2


def test_two_uncollected_months_in_a_row_are_not_guessed() -> None:
    figures = np.array(make_sample("rate").figures)
    figures[100:102] = np.nan
    with pytest.raises(CannotForecastError, match="two neighbouring"):
        bridged(Sample("rate", pd.Period("2000-01", "M"), figures))
    rates = Sample("rate", pd.Period("2000-01", "M"), np.array([1.0, np.nan, 4.0]))
    assert bridged(rates).figures.tolist() == [1.0, 2.5, 4.0]


def test_a_short_sample_gives_no_forecast() -> None:
    assert predict(NoChange(), make_sample("rate", 59 + 41), 1).errors_used == 40
    with pytest.raises(CannotForecastError, match="only 39 past errors"):
        predict(NoChange(), make_sample("rate", 59 + 40), 1)


def test_several_steps_together_equal_each_one_alone() -> None:
    """One call for every horizon must change nothing, including where some horizons fail."""
    gap = np.array(make_sample("index").figures)
    gap[-8] = np.nan
    with_gap = Sample("index", pd.Period("1990-04", "M"), gap)
    cases = [(model, make_sample(measure)) for measure, model in ALL]
    cases += [(BaseEffect(), with_gap), (NoChange(), make_sample("rate", 59 + 45))]
    refused = 0
    for model, sample in cases:
        together = predict_each(model, sample, [1, 5, 14, 17])
        for steps, result in together.items():
            if isinstance(result, CannotForecastError):
                refused += 1
                with pytest.raises(CannotForecastError, match=str(result)):
                    predict(model, sample, steps)
            else:
                assert result == predict(model, sample, steps)
    assert refused == 2  # 45 dates leave 40 errors at step 5, but only 31 at step 14


class Noted(NoChange):
    """A method that says some of its past fits went wrong."""

    def forecasts(self, sample: Sample, steps: Sequence[int], since: int = 0) -> History:
        last = len(sample) - 1
        late = (last - 5, last - 4, last - 1)
        past = PastFits(tuple(range(since, last)), late[1:], late, late, (since,))
        return History(super().forecasts(sample, steps).values, OwnFit("x 1", {"a": 1.0}), past)


def test_each_forecast_names_only_the_dates_behind_its_own_interval() -> None:
    """Five steps ahead, the last five dates have no outcome yet, so they gave no past error."""
    sample = make_sample("rate")  # 170 months
    found = predict_each(Noted(), sample, [1, 5])
    near, far = found[1], found[5]
    assert isinstance(near, Prediction)
    assert isinstance(far, Prediction)
    assert near.notes is not None
    assert far.notes is not None
    last = sample.last
    assert near.notes.refits_failed == (str(last - 5), str(last - 4), str(last - 1))
    assert far.notes.carried == far.notes.refits_failed == (str(last - 5),)
    assert (near.notes.refits, far.notes.refits) == (near.errors_used, far.errors_used)
    assert (near.notes.refits_retried, far.notes.refits_retried) == (2, 0)
    assert far.notes.unfitted == (str(sample.first + 59),)
    plain = predict_each(NoChange(), sample, [1])[1]
    assert isinstance(plain, Prediction)
    assert plain.notes is None


# Intervals


@pytest.mark.parametrize("tails", [3, 5, 30])
def test_the_fit_matches_a_general_optimiser(tails: int) -> None:
    errors = 0.7 * np.random.default_rng(tails).standard_t(tails, 150)

    def loss(df: int) -> Callable[[float], float]:
        return lambda logscale: -float(stats.t.logpdf(errors, df, scale=math.exp(logscale)).sum())

    fits = {
        df: optimize.minimize_scalar(loss(df), bounds=(-4, 4), method="bounded",
                                     options={"xatol": 1e-11})
        for df in range(3, 31)
    }  # fmt: skip
    best = min(fits, key=lambda df: fits[df].fun)
    fitted = fit_student_t(1.5, errors)
    assert fitted.df == best
    assert fitted.scale == pytest.approx(math.exp(fits[best].x), rel=1e-6)
    low, high = fitted.interval(80)
    assert low == pytest.approx(stats.t.ppf(0.1, best, 1.5, fitted.scale), abs=1e-10)
    assert (low, high) == pytest.approx((fitted.quantile(0.1), fitted.quantile(0.9)))


def test_a_constant_bias_widens_the_interval() -> None:
    errors = np.random.default_rng(1).normal(0, 1, 200)
    assert fit_student_t(0, errors + 2).scale > 1.5 * fit_student_t(0, errors).scale


def test_errors_that_give_no_width_are_refused() -> None:
    for zeros in (30, 39, 40):
        with pytest.raises(CannotForecastError, match="exactly zero"):
            fit_student_t(0, np.array([0.0] * zeros + [1.0] * (40 - zeros)))
    assert fit_student_t(0, np.array([0.0] * 28 + [1.0] * 12)).scale > 0
    with pytest.raises(ValueError, match="finite"):
        fit_student_t(0, np.array([1.0, np.nan]))
    with pytest.raises(ValueError, match="between 0 and 1"):
        StudentT(0, 1, 5).quantile(1)
