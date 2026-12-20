"""Small helpers that every parser shares."""

import numpy as np
import pandas as pd

from macrotelos.core.periods import Frequency, period_index
from macrotelos.data.records import RuleResult, ValidationFailedError


def fill_gaps(
    periods: pd.Series, values: pd.Series, flags: pd.Series | None, frequency: Frequency
) -> tuple[pd.Series, pd.Series]:
    """Index sorted figures by period, adding an empty row for each period the source left out."""
    numbers = periods.to_numpy(dtype=np.int64)
    full = np.arange(numbers[0], numbers[-1] + 1)
    index = period_index(full, frequency)
    filled = np.full(len(full), np.nan)
    filled[numbers - numbers[0]] = values.to_numpy(dtype=float)
    codes = np.full(len(full), "", dtype=object)
    if flags is not None:
        codes[numbers - numbers[0]] = flags.to_numpy()
    return pd.Series(filled, index=index), pd.Series(codes, index=index, dtype=object)


def failure(rule: str, detail: str, series_id: str | None = None) -> ValidationFailedError:
    """Build the error for a file that cannot be read safely."""
    return ValidationFailedError([RuleResult(rule, "fail", detail, series_id)])
