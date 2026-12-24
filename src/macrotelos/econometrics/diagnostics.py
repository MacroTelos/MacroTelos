"""Checks on residuals, and the forecast variance that a model claims for itself.

Neither is used for the published intervals, which come from past forecast errors.
"""

import numpy as np
from scipy.stats import chi2

from macrotelos.econometrics.search import Floats


def ljung_box(residuals: Floats, lags: int, estimated: int = 0) -> tuple[float, float]:
    """Return the Ljung-Box statistic and its p-value.

    A small p-value is evidence that the residuals are still correlated. `estimated` is the number
    of ARMA terms that were fitted, which lowers the degrees of freedom.
    """
    if lags <= estimated:
        raise ValueError("the test needs more lags than the model has ARMA terms")
    n = len(residuals)
    centred = residuals - residuals.mean()
    total = float(np.sum(centred**2))
    r = np.array([float(np.sum(centred[k:] * centred[:-k])) / total for k in range(1, lags + 1)])
    statistic = float(n * (n + 2) * np.sum(r**2 / (n - np.arange(1, lags + 1))))
    return statistic, float(chi2.sf(statistic, lags - estimated))


def shock_weights(ar: Floats, ma: Floats, steps: int) -> Floats:
    """Return how much one shock moves the series 0, 1, ... `steps - 1` periods later.

    `ar` and `ma` hold the terms from lag 1 on, with the signs of x(t) = ar x(t-1) + e(t) + ma
    e(t-1). A difference counts as an autoregressive term.
    """
    weights = np.zeros(steps)
    for j in range(steps):
        own = 1.0 if j == 0 else (ma[j - 1] if j <= len(ma) else 0.0)
        weights[j] = own + sum(ar[i] * weights[j - 1 - i] for i in range(min(j, len(ar))))
    return weights


def forecast_variances(weights: Floats, variance: float) -> Floats:
    """Return the model's own forecast variance 1, 2, ... steps ahead, given its parameters.

    It leaves out the error in the parameters, and assumes that the model is right.
    """
    return np.asarray(variance * np.cumsum(weights**2))
