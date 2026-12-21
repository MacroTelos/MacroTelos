"""The range of outcomes a forecast allows for."""

from dataclasses import dataclass
from math import lgamma

import numpy as np
from scipy.special import stdtrit

from macrotelos.core.errors import CannotForecastError
from macrotelos.forecasting.sample import Floats

LEVELS = (50, 80, 95)
FEWEST_DF, MOST_DF = 3, 30


@dataclass(frozen=True)
class StudentT:
    """A Student-t distribution. Fewer degrees of freedom (`df`) mean larger surprises."""

    centre: float
    scale: float
    df: int

    def quantile(self, probability: float) -> float:
        if not 0 < probability < 1:
            raise ValueError("a probability must lie between 0 and 1")
        return self.centre + self.scale * float(stdtrit(self.df, probability))

    def interval(self, level: int) -> tuple[float, float]:
        """Return the central interval that should hold `level` percent of outcomes."""
        half = self.scale * float(stdtrit(self.df, 0.5 + level / 200))
        return self.centre - half, self.centre + half


def fit_student_t(centre: float, errors: Floats) -> StudentT:
    """Set the width and the tails from past errors, by maximum likelihood.

    Errors are measured from zero, not from their own average. A method that was always too high
    therefore gets a wider interval, rather than having its bias hidden.

    Whole degrees of freedom from 3 to 30 are compared. Picking from a list, not a continuous
    search, gives the same answer on every computer.
    """
    squares = np.square(errors)
    if not len(errors) or not np.isfinite(squares).all():
        raise ValueError("past errors must be finite")
    if (squares == 0).mean() >= FEWEST_DF / (FEWEST_DF + 1):
        # Beyond this share the best-fitting width with 3 degrees of freedom is zero.
        raise CannotForecastError("at least 75% of past errors are exactly zero, so no width fits")
    df = np.arange(FEWEST_DF, MOST_DF + 1, dtype=np.float64)[:, np.newaxis]
    variance = np.full_like(df, squares.mean())
    for _ in range(10_000):
        weighted = (df + 1) * squares / (df + squares / variance)
        updated = weighted.mean(axis=1, keepdims=True)
        change = float(np.abs(np.log(updated / variance)).max())
        variance = updated
        if change < 1e-13:
            break
    else:
        raise CannotForecastError("the width of the interval could not be settled")
    constants = np.array(
        [lgamma((v + 1) / 2) - lgamma(v / 2) - np.log(v * np.pi) / 2 for v in df[:, 0]]
    )
    spread = np.log1p(squares / (df * variance)).mean(axis=1)
    likelihood = constants - np.log(variance[:, 0]) / 2 - (df[:, 0] + 1) / 2 * spread
    best = int(np.argmax(likelihood))
    return StudentT(float(centre), float(np.sqrt(variance[best, 0])), FEWEST_DF + best)
