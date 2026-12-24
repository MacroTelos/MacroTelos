"""The same inputs must give the same benchmark forecasts on every computer.

The expected file was written on an Apple-chip Mac from synthetic data. The automated checks compare
it on Linux, an Apple-chip Mac and an Intel Mac, and print the largest difference on each:

    uv run python -m tests.reproduction.test_forecast_numbers

Each computer must stay within 5e-7 of the file, so any two agree within 1e-6. Dates, counts,
editions and data fingerprints must match exactly. After a deliberate change of method, raise the
method's version and write the file again with `--write`.
"""

import platform
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from macrotelos.data.catalogue import load_catalogue
from macrotelos.data.demo import load_demo, open_demo
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import Workspace
from macrotelos.data.synthetic import SyntheticWorld
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.engine import make_forecasts
from tests.conftest import NOW, ROOT

EXPECTED = Path(__file__).with_name("expected_forecasts.csv")
KEY = ["target", "model", "model_version", "origin", "horizon"]
NUMBERS = [
    "centre",
    "scale",
    "lower_50",
    "upper_50",
    "lower_80",
    "upper_80",
    "lower_95",
    "upper_95",
]
EXACT = ["period", "steps", "df", "errors_used", "bridged", "vintage_id", "data_sha256"]
# The first full quarter, a crisis, the change of UK price source, and the uncollected month.
DAYS = [date(2007, 3, 31), date(2008, 12, 31), date(2018, 6, 30), date(2026, 6, 30)]
TOLERANCE = 5e-7


def produce(space: Workspace) -> pd.DataFrame:
    made = [
        forecast
        for day in DAYS
        for forecast in make_forecasts(space.known_at(day), space.catalogue, NOW, BENCHMARKS)
    ]
    table = pd.DataFrame([{c: getattr(f, c) for c in KEY + EXACT + NUMBERS} for f in made])
    return table.astype({"origin": str}).sort_values(KEY, ignore_index=True)


def differences(actual: pd.DataFrame) -> tuple[list[str], float]:
    """Columns that should match exactly but do not, and the largest difference in any number."""
    expected = pd.read_csv(EXPECTED, dtype={"model_version": str})
    if len(actual) != len(expected):
        return ["number of rows"], float("inf")
    wrong = [c for c in KEY + EXACT if actual[c].tolist() != expected[c].tolist()]
    return wrong, float((actual[NUMBERS] - expected[NUMBERS]).abs().max().max())


def test_forecasts_match_the_reference_file(full_demo: Workspace) -> None:
    actual = produce(full_demo)
    assert len(actual) == 4 * 54
    wrong, largest = differences(actual)
    assert wrong == []
    assert largest < TOLERANCE


def test_two_runs_are_identical(full_demo: Workspace) -> None:
    pd.testing.assert_frame_equal(produce(full_demo), produce(full_demo), check_exact=True)


@contextmanager
def demo_workspace() -> Iterator[Workspace]:
    with TemporaryDirectory() as folder:
        catalogue = load_catalogue(ROOT / "catalogue" / "series.yaml")
        licences = LicenceBook.load(ROOT / "policies")
        with open_demo(catalogue, licences, Path(folder), in_memory=True) as workspace:
            load_demo(workspace, SyntheticWorld())
            yield workspace


if __name__ == "__main__":  # pragma: no cover
    with demo_workspace() as space:
        table = produce(space)
    if sys.argv[1:] == ["--write"]:
        table.to_csv(EXPECTED, index=False)
        sys.exit()
    wrong, largest = differences(table)
    print(f"Computer: {platform.system()} {platform.machine()}, Python {platform.python_version()}")
    print(f"Forecasts compared: {len(table)}")
    print(f"Columns that must match exactly but do not: {', '.join(wrong) or 'none'}")
    print(f"Largest difference in any number: {largest:.3g} (allowed: {TOLERANCE:g})")
    sys.exit(1 if wrong or not largest < TOLERANCE else 0)
