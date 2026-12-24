"""Residual checks and the models' own forecast variances, against the library."""

import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.exponential_smoothing.ets import ETSModel
from statsmodels.tsa.statespace.sarimax import SARIMAX

from macrotelos.econometrics.airline import moving_average_terms
from macrotelos.econometrics.diagnostics import forecast_variances, ljung_box, shock_weights


def test_ljung_box_matches_the_library() -> None:
    for seed in range(20):
        noise = np.random.default_rng([43, seed]).standard_t(5, 150 + seed)
        residuals = noise + 0.2 * np.roll(noise, 1)
        table = acorr_ljungbox(residuals, lags=[12], model_df=2)
        assert ljung_box(residuals, 12, estimated=2) == pytest.approx(
            (table["lb_stat"].item(), table["lb_pvalue"].item()), abs=1e-10
        )
    with pytest.raises(ValueError, match="more lags"):
        ljung_box(noise, 2, estimated=2)


def test_forecast_variances_match_the_library() -> None:
    """Long samples, so that the library's variance no longer depends on where the series began."""
    x = 5 + np.cumsum(np.random.default_rng(44).standard_normal(600))
    cases = {
        (2, 0, 0): (np.array([0.5, 0.2]), np.array([])),
        (1, 0, 1): (np.array([0.6]), np.array([-0.3])),
    }
    for order, (ar, ma) in cases.items():
        model = SARIMAX(x, order=order)
        library = model.filter([*ar, *ma, 0.7]).get_forecast(12).var_pred_mean
        ours = forecast_variances(shock_weights(ar, ma, 12), 0.7)
        assert ours == pytest.approx(library, abs=1e-10)
    # Airline: the two differences count as 13 autoregressive terms. By default the library starts
    # from a very large variance in place of an infinite one, so ask for its exact version.
    differences = np.zeros(13)
    differences[[0, 11, 12]] = 1, 1, -1
    terms = moving_average_terms(np.array([[-0.4, -0.6]]))[0]
    model = SARIMAX(x, order=(0, 1, 1), seasonal_order=(0, 1, 1, 12), use_exact_diffuse=True)
    model.ssm.tolerance = 0
    library = model.filter([-0.4, -0.6, 0.7]).get_forecast(17).var_pred_mean
    ours = forecast_variances(shock_weights(differences, terms, 17), 0.7)
    assert ours == pytest.approx(library, abs=1e-10)
    # Damped trend: the same forecasts as an ARIMA(1,1,2) with these terms.
    alpha, beta, damping = 0.8, 0.3, 0.9
    ar = np.array([1 + damping, -damping])
    ma = np.array([alpha * (1 + beta * damping) - 1 - damping, damping * (1 - alpha)])
    ours = forecast_variances(shock_weights(ar, ma, 17), 0.7)
    ets = ETSModel(pd.Series(x), error="add", trend="add", damped_trend=True)
    fit = ets.smooth([alpha, alpha * beta, damping, 5.0, 0.0])
    found = fit.get_prediction(start=600, end=616).forecast_variance / fit.mse
    assert ours / 0.7 == pytest.approx(np.asarray(found), abs=1e-10)
