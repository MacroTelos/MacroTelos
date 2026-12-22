"""The autoregression and its lag choice, against the library and against known answers."""

import numpy as np
import pytest
from statsmodels.tsa.ar_model import AutoReg, ar_select_order

from macrotelos.econometrics.autoregression import fit_autoregression
from macrotelos.econometrics.search import Floats

# The three settings fixed before the build: coefficients, figures and the largest lag tried.
SETTINGS = {
    "clear": ((0.5, 0.3), 240, 4),
    "long": ((0.4, 0.2), 480, 13),
    "weak": ((0.4, 0.2), 240, 4),
}


def simulate(setting: str, seed: int) -> Floats:
    (first, second), length, _ = SETTINGS[setting]
    e = np.random.default_rng([2102, seed, length]).standard_normal(length + 100)
    x = np.zeros(length + 100)
    for t in range(2, len(x)):
        x[t] = 0.3 + first * x[t - 1] + second * x[t - 2] + e[t]
    return x[100:]


@pytest.mark.parametrize("setting", SETTINGS)
def test_lag_and_coefficients_match_the_library(setting: str) -> None:
    """All 1,200 lags must be the same, and all coefficients within 1e-6."""
    most = SETTINGS[setting][2]
    for seed in range(400):
        x = simulate(setting, seed)
        ours = fit_autoregression(x, most)
        chosen = ar_select_order(x, most, ic="bic", trend="c").ar_lags or []
        assert len(ours) - 1 == len(chosen), seed
        library = AutoReg(x, len(chosen), trend="c", hold_back=most).fit().params
        assert ours == pytest.approx(library, abs=1e-6)


@pytest.mark.parametrize("setting", ["clear", "long"])
def test_the_true_lag_is_found_nine_times_in_ten(setting: str) -> None:
    most = SETTINGS[setting][2]
    fits = [fit_autoregression(simulate(setting, 5000 + s), most) for s in range(1000)]
    assert sum(len(fit) == 3 for fit in fits) >= 900


def test_a_lag_that_repeats_another_is_never_used() -> None:
    """A pattern that repeats every 3 periods is explained by 3 lags at most, exactly."""
    x = np.tile([1.0, 2.0, 4.0], 40)
    assert len(fit_autoregression(x, 6)) <= 4
