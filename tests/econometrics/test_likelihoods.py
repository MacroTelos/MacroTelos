"""Our likelihoods and forecasts, against the covariance matrix and against the library."""

import warnings

import numpy as np
import pytest
from statsmodels.tsa.ar_model import AutoReg
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

from macrotelos.econometrics import likelihoods
from macrotelos.econometrics.airline import AirlineFits, moving_average_terms, twice_differenced
from macrotelos.econometrics.arma import ArmaFits
from macrotelos.econometrics.autoregression import autoregression_forecasts, fit_autoregression
from macrotelos.econometrics.damped_trend import DampedTrendFits, DampedTrendProblem
from macrotelos.econometrics.search import Floats
from validation.reference import AirlineReference, ArmaReference, DampedReference
from validation.series import SETTINGS, Kind, Recipe

EXACT = 1e-10
POINTS: dict[Kind, list[tuple[float, ...]]] = {
    "airline": [(-0.4, -0.6), (0.3, 0.2), (-0.2, -1.0), (0.95, -0.99), (0.0, 0.0)],
    "arma": [(0.5, 0.2), (0.9, -0.8), (-0.99, 1.0), (0.3, -1.0), (0.0, 0.0)],
    "damped": [(1, 0, 0.9), (0.9, 0.3, 0.9), (0.3, 1.0, 0.98), (0.8, 0.05, 0.8), (0.05, 0.4, 0.9)],
}


def series(kind: Kind, which: int, length: int = 180) -> Floats:
    setting = SETTINGS[kind][which]
    return Recipe(kind, setting, "heavy" if which % 2 else "normal", length, (41, which)).make()


@pytest.mark.parametrize("which", range(5))
def test_one_pass_gives_the_likelihood_of_every_shorter_sample(which: int) -> None:
    ends = (60, 121, 179)
    p, g, u = (series(kind, which) for kind in ("airline", "arma", "damped"))
    points = np.array(POINTS["airline"])
    terms = moving_average_terms(points)
    ours = likelihoods.moving_average_likelihoods(twice_differenced(p), terms)
    for end in ends:
        prices = AirlineReference(p[: end + 1])
        expected = [prices.log_likelihood(x) for x in points]
        assert ours[:, end - 13] == pytest.approx(expected, abs=1e-8)
    points = np.array(POINTS["arma"])
    ours, means = likelihoods.arma_likelihoods(g, *points.T)
    for end in ends:
        growth = ArmaReference(g[: end + 1])
        assert ours[:, end] == pytest.approx([growth.log_likelihood(x) for x in points], abs=1e-8)
        assert means[:, end] == pytest.approx([growth.best_mean(x) for x in points], abs=1e-8)
    points = np.array(POINTS["damped"])
    alpha, share, damping = points.T
    ours = likelihoods.damped_trend_likelihoods(u, alpha, alpha * share, damping)
    for end in ends:
        rate = DampedReference(u[: end + 1])
        problem = DampedTrendProblem(u[: end + 1])
        expected = [rate.log_likelihood(x) for x in points]
        assert ours[:, end] == pytest.approx(expected, abs=1e-8)
        assert [problem.log_likelihood(x) for x in points] == pytest.approx(expected, abs=1e-8)
        for x in points:
            assert problem.solve(x)[1] == pytest.approx(rate.start(x), abs=1e-7)


@pytest.mark.parametrize("which", range(5))
def test_airline_forecasts_match_the_library_and_the_covariance_matrix(which: int) -> None:
    """The library stops updating its filter early to save time. That is switched off here."""
    p, ends = series("airline", which), np.array([100, 150, 179])
    point = np.array(POINTS["airline"][which])
    ours = AirlineFits(p).forecasts(np.tile(point, (3, 1)), ends, 17)
    for row, end in enumerate(ends):
        w = twice_differenced(p[: end + 1])
        model = SARIMAX(w, order=(0, 0, 1), seasonal_order=(0, 0, 1, 12), concentrate_scale=True)
        model.ssm.tolerance = 0
        path = p[: end + 1].tolist()
        for change in model.filter(point).forecast(17):
            path.append(path[-1] + path[-12] - path[-13] + change)
        assert ours[row] == pytest.approx(path[-17:], abs=EXACT)
        whole = np.append(p[: end + 1], ours[row])
        exact = AirlineReference(p[: end + 1]).forecasts(point, 17)
        assert whole[-17:] - whole[-29:-12] == pytest.approx(exact, abs=EXACT)


@pytest.mark.parametrize("which", range(5))
def test_arma_forecasts_match_the_library_and_the_covariance_matrix(which: int) -> None:
    g, ends = series("arma", which), np.array([60, 120, 179])
    phi, theta = POINTS["arma"][which]
    ours = ArmaFits(g).forecasts(np.tile([phi, theta, 0.45], (3, 1)), ends, 6)
    for row, end in enumerate(ends):
        x = g[: end + 1]
        model = ARIMA(x, order=(1, 0, 1), concentrate_scale=True)
        model.ssm.tolerance = 0
        assert ours[row] == pytest.approx(
            model.filter(np.array([0.45, phi, theta])).forecast(6), abs=EXACT
        )
        exact = ArmaReference(x)
        assert ours[row] == pytest.approx(
            exact.forecasts(np.array([phi, theta, 0.45 / exact.unit]), 6), abs=EXACT
        )


@pytest.mark.parametrize("which", range(5))
def test_damped_trend_forecasts_match_the_library(which: int) -> None:
    u, ends = series("damped", which), np.array([60, 120, 179])
    alpha, share, damping = POINTS["damped"][which]
    given = [alpha, alpha * share, damping, 19.8, 0.03]
    ours = DampedTrendFits(u).forecasts(np.tile(given, (3, 1)), ends, 17)
    for row, end in enumerate(ends):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                u[: end + 1],
                trend="add",
                damped_trend=True,
                initialization_method="known",
                initial_level=given[3],
                initial_trend=given[4],
            )
            fit = model.fit(alpha, alpha * share, damping_trend=damping, optimized=False)
        assert ours[row] == pytest.approx(fit.forecast(17), abs=EXACT)


def test_autoregression_forecasts_match_the_library() -> None:
    for which in range(5):
        g = series("arma", which)
        for lag in (0, 1, 4):
            fit = AutoReg(g, lag, trend="c").fit()
            given = np.zeros((1, 5))
            given[0, : lag + 1] = fit.params
            recent = g[:-5:-1][None]
            ours = autoregression_forecasts(recent, given, 8)[0]
            assert ours == pytest.approx(fit.forecast(8), abs=EXACT)


def test_a_constant_or_short_series_is_refused_with_a_reason() -> None:
    flat = np.full(100, 4.2)
    for history in (AirlineFits, ArmaFits, DampedTrendFits):
        with pytest.raises(Exception, match="never change"):
            history(flat).fit(99)
    with pytest.raises(Exception, match="never change"):
        fit_autoregression(flat, 4)
    with pytest.raises(Exception, match="too few"):
        fit_autoregression(np.arange(9.0) ** 2, 4)
