"""Intervals of the models that estimate, on artificial data from the model's own process.

Only the autoregression is quick enough to run on every change, and with fewer draws. The full
validation run judges every model on 5,000 draws or more. See validation/REPORT.md.
"""

import pytest

from validation.coverage import Case, inside

DRAWS = 2_000


@pytest.mark.parametrize("case", [Case("ar_bic", "level", 500, 2)], ids=lambda c: c.model)
def test_intervals_hold_what_they_claim(case: Case) -> None:
    held = [inside(case, seed=508, draw=i) for i in range(DRAWS)]
    assert 78 <= 100 * sum(80 in levels for levels in held) / DRAWS <= 82
    assert 94 <= 100 * sum(95 in levels for levels in held) / DRAWS <= 96
