"""The lag choice of the autoregression, against the library and against the truth."""

from dataclasses import dataclass

import numpy as np
from statsmodels.tsa.ar_model import AutoReg, ar_select_order

from macrotelos.econometrics.autoregression import fit_autoregression
from macrotelos.econometrics.search import Floats

# The three settings fixed before the build: coefficients, figures and the largest lag tried.
SETTINGS = {
    "clear": ((0.5, 0.3), 240, 4),
    "long": ((0.4, 0.2), 480, 13),
    "weak": ((0.4, 0.2), 240, 4),
}
TRUE_LAG = 2


@dataclass(frozen=True)
class LagResult:
    """The lag we chose, the library's, and the largest difference in any coefficient."""

    ours: int
    library: int
    gap: float


def simulate(setting: str, *seed: int) -> Floats:
    """Make an AR(2) with a constant of 0.3."""
    (first, second), length, _ = SETTINGS[setting]
    e = np.random.default_rng([*seed, length]).standard_normal(length + 100)
    x = np.zeros(length + 100)
    for t in range(2, len(x)):
        x[t] = 0.3 + first * x[t - 1] + second * x[t - 2] + e[t]
    return x[100:]


def lag_found(setting: str, *seed: int) -> int:
    """Return the lag that our criterion chooses."""
    return len(fit_autoregression(simulate(setting, *seed), SETTINGS[setting][2])) - 1


def against_the_library(setting: str, *seed: int) -> LagResult:
    """Choose the lag and fit with both. Coefficients are compared at our lag."""
    most = SETTINGS[setting][2]
    x = simulate(setting, *seed)
    ours = fit_autoregression(x, most)
    lag = len(ours) - 1
    chosen = ar_select_order(x, most, ic="bic", trend="c").ar_lags or []
    library = AutoReg(x, lag, trend="c", hold_back=most).fit().params
    return LagResult(lag, len(chosen), float(np.abs(ours - library).max()))
