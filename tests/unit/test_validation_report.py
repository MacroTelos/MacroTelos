"""The committed validation report: complete, and free of anything personal or private."""

import re

import pytest

from macrotelos.core.config import load_settings
from validation.report import REPORT
from validation.run import CONFIGURATION, count, reason_kind

PRIVATE = {
    "a folder on somebody's computer": r"/Users/|/home/|/private/|/var/folders|[A-Z]:\\",
    "an email address": r"[\w.+-]+@[\w-]+\.\w+",
    "the private repository": r"(?i)macrotelos-internal|PHASE_2|MASTER_SPEC|CLAUDE",
    "a computer's name": r"(?i)\.local\b|macbook",
}


@pytest.fixture(scope="module")
def report() -> str:
    if not REPORT.exists():
        pytest.skip("no report has been committed yet")
    return REPORT.read_text(encoding="utf-8")


@pytest.mark.parametrize("what", PRIVATE)
def test_the_report_holds_nothing_private(report: str, what: str) -> None:
    assert re.findall(PRIVATE[what], report) == []


def test_the_report_holds_everything_asked_for(report: str) -> None:
    assert re.search(r"Source commit \| `[0-9a-f]{40}`", report)
    for heading in ("Python", "Operating system", "Processor type", "Failed", "Retried"):
        assert f"| {heading} | " in report
    for package in ("numpy", "scipy", "pandas", "statsmodels"):
        assert re.search(rf"\| {package} \| \d", report)
    for part, choices in CONFIGURATION.items():
        assert f'"{part}": {{' in report
        assert f'"seed": {choices.get("seed", 3101)}' in report
    for number in range(1, 19):
        assert re.search(
            rf"^\| {number} \| .* \| (Met|\*\*Not met\*\*|Not judged here) \| ", report, re.M
        )
    assert "uv run python -m validation.run" in report
    assert "## Time taken" in report


def test_reasons_are_counted_without_any_figure_or_series() -> None:
    assert reason_kind("only 39 past errors, and an interval needs at least 40") == (
        "only past errors, and an interval needs at least"
    )
    assert "GBR" not in reason_kind("GBR.cpi has no edition by 2004-01-31")
    assert count([]) == {}
    assert load_settings({}).data_dir.name == "data"
