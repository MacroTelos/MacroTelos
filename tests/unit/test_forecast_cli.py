"""The forecast commands, on synthetic data."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from macrotelos.cli import app
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.estimated import Autoregression
from macrotelos.forecasting.records import ForecastStore
from tests.conftest import ROOT, SMALL_WORLD

run = CliRunner()


@pytest.fixture
def folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("MACROTELOS_ROOT", str(ROOT))
    monkeypatch.setenv("MACROTELOS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("macrotelos.cli.SyntheticWorld", lambda: SMALL_WORLD)
    # Only the quick models. The automated checks run the whole command with every model.
    quick = {m: (*BENCHMARKS[m], Autoregression(m)) for m in BENCHMARKS}
    monkeypatch.setattr("macrotelos.cli.MODELS", quick)
    return tmp_path


def make(first: str, last: str, *options: str) -> tuple[int, str]:
    command = ["forecast", "make", "--from", first, "--to", last, "--demo", *options]
    result = run.invoke(app, command)
    return result.exit_code, result.output


def test_make_show_and_count(folder: Path) -> None:
    assert run.invoke(app, ["data", "demo"]).exit_code == 0
    code, output = make("2019-03", "2019-06")
    assert code == 0, output
    assert "264 forecasts planned from 4 dates" in output  # 82 at a quarter end, 50 otherwise
    assert "264 made, 0 not possible" in output
    assert "264 added. 0 were already stored" in output
    # A stored forecast is compared in every field, so two processes gave the same figures as one.
    assert "0 added. 264 were already stored" in make("2019-03", "2019-06", "--workers", "2")[1]
    only = make("2019-03", "2019-06", "--benchmarks-only")[1]
    assert "168 forecasts planned from 4 dates" in only
    assert "0 added. 168 were already stored" in only

    shown = run.invoke(app, ["forecast", "show", "USA.cpi", "--made", "2019-06", "--demo"])
    assert shown.exit_code == 0, shown.output
    for expected in (
        "Not a forecast made in advance",
        "ed:201906",
        "SYNTHETIC DATA",
        "base_effect",
        "nowcast",
        "95%",
        "100 x log",
    ):
        assert expected in shown.output

    counted = run.invoke(app, ["forecast", "scoreable", "--demo", "--reasons"])
    assert counted.exit_code == 0, counted.output
    assert "Outcome: plus_3_months, 2019-12" in counted.output
    assert "no forecast was stored" in counted.output
    with ForecastStore(folder / "demo" / "forecasts.duckdb") as store:
        assert len(store.read()) == 264


def test_a_forecast_that_could_not_be_made_shows_why(folder: Path) -> None:
    run.invoke(app, ["data", "demo"])
    # A month before the first OECD edition here. Only UK inflation, from ONS, goes back further.
    code, output = make("2018-12", "2018-12")
    assert code == 0, output
    assert "15 made, 67 not possible" in output
    shown = run.invoke(app, ["forecast", "show", "USA.gdp", "--made", "2018-12", "--demo"])
    assert "not made: Nothing is stored for 'USA.gdp'" in shown.output


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["make", "--from", "2019-01", "--to", "2019-02"], "Nothing is stored yet"),
        (["show", "USA.cpi", "--made", "2019-01"], "No forecast of 'USA.cpi'"),
        (["scoreable"], "No forecasts are stored"),
    ],
)
def test_commands_on_an_empty_store(folder: Path, arguments: list[str], message: str) -> None:
    result = run.invoke(app, ["forecast", *arguments, "--demo"])
    assert result.exit_code == 1
    assert message in result.output


def test_a_future_date_is_refused(folder: Path) -> None:
    run.invoke(app, ["data", "demo"])
    code, output = make("2026-11", "2026-12")
    assert code == 1
    assert "The data were last downloaded on 2026-12-20" in output
