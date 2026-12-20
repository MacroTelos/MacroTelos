import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from macrotelos.cli import app
from macrotelos.data import demo as demo_module
from macrotelos.data.pipeline import Workspace
from macrotelos.data.report import quality_report
from macrotelos.data.synthetic import SyntheticWorld
from tests.conftest import ROOT, SMALL_WORLD

run = CliRunner()


@pytest.fixture(autouse=True)
def folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("MACROTELOS_ROOT", str(ROOT))
    monkeypatch.setenv("MACROTELOS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("macrotelos.cli.SyntheticWorld", lambda: SMALL_WORLD)
    return tmp_path


def test_the_demonstration_from_start_to_finish(folder: Path) -> None:
    made = run.invoke(app, ["data", "demo"])
    assert made.exit_code == 0, made.output
    assert "SYNTHETIC DATA, NOT REAL" in made.output

    status = run.invoke(app, ["data", "status", "--demo"])
    assert "synthetic.oecd.stes_rev.USA.M.CP" in status.output

    shown = run.invoke(app, ["data", "show", "USA.cpi", "--as-of", "2019-06-30", "--demo"])
    assert shown.exit_code == 0, shown.output
    for expected in ("ed:201906", "evidence    vintage", "SYNTHETIC DATA", "12-month %"):
        assert expected in shown.output

    report = folder / "report.md"
    assert run.invoke(app, ["data", "report", str(report), "--demo"]).exit_code == 0
    text = report.read_text()
    assert "Not real statistics" in text
    assert "accessed on 2026-12-20" in text

    drawn = run.invoke(
        app, ["data", "charts", str(folder / "c"), "--as-of", "2019-12-31", "--demo"]
    )
    assert drawn.exit_code == 0, drawn.output
    assert len(list((folder / "c").glob("*.png"))) == 4

    again = run.invoke(app, ["data", "rebuild", "--demo"])
    assert again.exit_code == 0, again.output
    assert "Identical" in again.output


def test_the_demonstration_never_touches_the_real_store(folder: Path) -> None:
    run.invoke(app, ["data", "demo"])
    assert [p.name for p in folder.iterdir()] == ["demo"]


def test_problems_are_one_clear_line() -> None:
    result = run.invoke(app, ["data", "show", "USA.cpi", "--as-of", "2019-06-30"])
    assert result.exit_code == 1
    assert "Traceback" not in result.output
    assert "Nothing is stored for 'USA.cpi'" in result.output


def test_an_empty_store_is_reported_plainly(folder: Path) -> None:
    assert "Nothing is stored yet." in run.invoke(app, ["data", "status"]).output
    target = folder / "r.md"
    run.invoke(app, ["data", "report", str(target)])
    assert "Nothing is stored yet." in target.read_text()


def test_the_default_world_covers_every_edition() -> None:
    """The short test world is a stand-in. The real demonstration must be the full one."""
    world = SyntheticWorld()
    assert (world.first_edition, world.last_edition) == ("1999-02", "2026-12")
    assert demo_module.RETRIEVED.year == 2026


def test_fetching_is_refused_while_a_policy_is_unsigned(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    policies = folder / "project" / "policies"
    (folder / "project" / "catalogue").mkdir(parents=True)
    policies.mkdir()
    for path in (ROOT / "policies").glob("*.yaml"):
        lines = path.read_text().splitlines()
        kept = [x for x in lines if not x.startswith(("reviewed_by:", "reviewed_on:"))]
        (policies / path.name).write_text("\n".join(kept))
    shutil.copy(ROOT / "catalogue" / "series.yaml", folder / "project" / "catalogue")
    shutil.copy(ROOT / "pyproject.toml", folder / "project")
    monkeypatch.setenv("MACROTELOS_ROOT", str(folder / "project"))
    for source in ("oecd", "ons"):
        result = run.invoke(app, ["data", "fetch", source])
        assert result.exit_code == 1
        assert f"Nobody has signed policies/{source}.yaml" in result.output
    assert not list(folder.rglob("*.gz"))


def test_the_report_lists_every_planted_fault(full_demo: Workspace) -> None:
    report = quality_report(full_demo)
    for expected in (
        "no figure for 2025-10",
        "starts at 1997Q1, was 1960Q1",
        "levels are 0.25 times the previous vintage",
        "now GBR.CPI\n",
        "now GBR.CPIH\n",
        "levels rescaled by 0.92",
        "ed:201111: ends at 2011-05",
    ):
        assert expected in report
