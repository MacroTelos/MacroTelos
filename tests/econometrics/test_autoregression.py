"""The autoregression and its lag choice, against the library and against known answers."""

import numpy as np
import pytest

from macrotelos.econometrics.autoregression import fit_autoregression
from validation.lags import SETTINGS, TRUE_LAG, against_the_library, lag_found


@pytest.mark.parametrize("setting", SETTINGS)
def test_lag_and_coefficients_match_the_library(setting: str) -> None:
    """All 1,200 lags must be the same, and all coefficients within 1e-6."""
    for seed in range(400):
        found = against_the_library(setting, 2102, seed)
        assert found.ours == found.library, seed
        assert found.gap <= 1e-6


@pytest.mark.parametrize("setting", ["clear", "long"])
def test_the_true_lag_is_found_nine_times_in_ten(setting: str) -> None:
    assert sum(lag_found(setting, 2102, 5000 + s) == TRUE_LAG for s in range(1000)) >= 900


def test_a_lag_that_repeats_another_is_never_used() -> None:
    """A pattern that repeats every 3 periods is explained by 3 lags at most, exactly."""
    x = np.tile([1.0, 2.0, 4.0], 40)
    assert len(fit_autoregression(x, 6)) <= 4
