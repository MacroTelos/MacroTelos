"""Stored forecasts from the models that estimate, on the real editions. Counts only.

No forecast is compared with an outcome, no model with another, and no interval width is read. Make
the forecasts first, which takes about an hour, then run the tests:

    uv run macrotelos forecast make --from 2004-01 --to 2026-11 --workers 8
    uv run pytest -m realdata
"""

import json
from collections import Counter

import pytest

from macrotelos.core.config import load_settings
from macrotelos.data.catalogue import load_catalogue
from macrotelos.forecasting.estimated import ESTIMATED
from macrotelos.forecasting.records import Forecast, ForecastStore
from tests.conftest import ROOT
from validation.run import planned

pytestmark = pytest.mark.realdata
FAILED = "estimation did not converge after the declared retry"
ESTIMATING = {model.name for models in ESTIMATED.values() for model in models}


@pytest.fixture(scope="module")
def stored() -> list[Forecast]:
    path = load_settings({}).data_dir / "forecasts.duckdb"
    if not path.exists():
        pytest.skip("no forecasts are stored on this computer")
    with ForecastStore(path) as store:
        found = store.read()
    if not ESTIMATING & {f.model for f in found}:
        pytest.skip("no model that estimates has been run on the real data")
    return found


def test_2b_criterion_13_every_planned_forecast_is_accounted_for(stored: list[Forecast]) -> None:
    catalogue = load_catalogue(ROOT / "catalogue" / "series.yaml")
    assert len(stored) == planned(catalogue, sorted({f.origin for f in stored}))
    for f in stored:
        assert (f.reason == "") == (f.status == "made") == (f.centre is not None)


def test_every_reason_for_no_forecast_is_a_known_one(stored: list[Forecast]) -> None:
    refused = Counter(
        (f.target, f.reason == FAILED)
        for f in stored
        if f.model in ESTIMATING and f.status == "not_made"
    )
    # Either the fit failed, or UK inflation had no usable edition yet.
    assert {target for target, failed in refused if not failed} <= {"GBR.cpi"}


def test_the_dates_that_failed_are_the_ones_on_earlier_parameters(stored: list[Forecast]) -> None:
    """With a fit at every date, a date that fails must be on one of the two other lists."""
    made = [f for f in stored if f.model in ESTIMATING and f.status == "made"]
    assert made
    for f in made:
        assert json.loads(f.settings)["model"]["refit_every"] == 1
        failed, carried, unfitted = (
            (dates or "").split() for dates in (f.refits_failed, f.carried, f.unfitted)
        )
        assert failed == sorted([*carried, *unfitted])
        assert len(failed) <= (f.refits or 0)
        assert (f.errors_used or 0) <= (f.refits or 0) - len(unfitted)


def test_every_stored_fit_can_be_repeated(stored: list[Forecast]) -> None:
    """Parameters, versions, edition and settings are all there."""
    for f in stored:
        if f.model in ESTIMATING and f.status == "made":
            assert f.parameters
            assert f.software
            assert "statsmodels" in f.software
            assert f.vintage_id
            assert f.data_sha256
            assert str(f.sample_last) < f.period
