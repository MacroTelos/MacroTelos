"""The `macrotelos` command."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import httpx
import typer

from macrotelos.core.config import Settings, load_settings
from macrotelos.core.errors import MacroTelosError
from macrotelos.data.catalogue import load_catalogue
from macrotelos.data.charts import draw_charts
from macrotelos.data.demo import load_demo, open_demo
from macrotelos.data.download import Downloader
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import IngestReport, Workspace, fetch, rebuild, verify
from macrotelos.data.report import quality_report
from macrotelos.data.store import Store
from macrotelos.data.synthetic import SyntheticWorld
from macrotelos.data.validate import comparable

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)
data = typer.Typer(no_args_is_help=True, help="Store and read every published version of a series.")
app.add_typer(data, name="data")

Demo = Annotated[bool, typer.Option("--demo", help="Use the synthetic data, not real data.")]


@app.callback()
def main() -> None:
    """MacroTelos: forecasting with only what was known at the time."""


@contextmanager
def _errors() -> Iterator[None]:
    """Show expected problems as one clear message instead of a traceback."""
    try:
        yield
    except MacroTelosError as error:
        typer.secho(str(error), fg="red", err=True)
        raise typer.Exit(1) from error


def _open(settings: Settings, demo: bool) -> Workspace:
    if not demo:
        return Workspace.open(settings)
    catalogue = load_catalogue(settings.catalogue_file)
    licences = LicenceBook.load(settings.policies_dir)
    return open_demo(catalogue, licences, settings.data_dir / "demo")


def _downloader(settings: Settings, workspace: Workspace, client: httpx.Client) -> Downloader:
    return Downloader(client, workspace.archive, workspace.licences, settings.contact_url)


def _show(report: IngestReport) -> None:
    typer.echo(f"Added {report.added} vintages. {report.already_stored} were already stored.")
    warnings = [r for r in report.problems if r.outcome == "warn"]
    notes = len(report.problems) - len(warnings)
    if warnings or notes:
        typer.echo(f"{len(warnings)} warnings and {notes} notes. See: macrotelos data report")
    for skipped in report.skipped:
        typer.secho(f"Skipped {skipped}", fg="yellow", err=True)


@data.command("demo")
def demo_command() -> None:
    """Build a demonstration store from made-up data. Needs no network and no permissions."""
    with _errors():
        settings = load_settings()
        with _open(settings, demo=True) as workspace:
            _show(load_demo(workspace, SyntheticWorld()))
    typer.echo(
        "SYNTHETIC DATA, NOT REAL. Try: macrotelos data show GBR.cpi --as-of 2010-06-30 --demo"
    )


@data.command("fetch")
def fetch_command(source: Annotated[str, typer.Argument(help="oecd or ons")]) -> None:
    """Download, check and store one source. Its policy must be signed first."""
    with _errors():
        settings = load_settings()
        with (
            _open(settings, demo=False) as workspace,
            httpx.Client(timeout=120) as client,
        ):
            _show(fetch(workspace, _downloader(settings, workspace, client), source))


@data.command("status")
def status_command(demo: Demo = False) -> None:
    """Show which sources are cleared for use and what is stored."""
    with _errors(), _open(load_settings(), demo) as workspace:
        for source in workspace.licences.sources:
            policy = workspace.licences.get(source)
            state = f"signed on {policy.reviewed_on}" if policy.signed else "NOT SIGNED, blocked"
            typer.echo(f"{source:<10} {state}")
        summary = workspace.store.summary()
        typer.echo("")
        if summary.empty:
            typer.echo("Nothing is stored yet.")
            return
        columns = [
            "series_id",
            "vintages",
            "last_issue",
            "figures",
            "gaps",
            "last_period",
        ]
        typer.echo(summary[columns].to_string(index=False))
        counts = workspace.store.results()["outcome"].value_counts()
        typer.echo(f"\n{counts.get('warn', 0)} warnings, {counts.get('note', 0)} notes")


@data.command("show")
def show_command(
    target: Annotated[str, typer.Argument(help="For example GBR.cpi")],
    as_of: Annotated[
        datetime,
        typer.Option("--as-of", formats=["%Y-%m-%d"], help="End of this day, UTC"),
    ],
    last: Annotated[int, typer.Option(min=1, help="How many periods to print")] = 12,
    assume_release: Annotated[
        bool,
        typer.Option("--assume-release", help="Allow weaker evidence where no vintage exists"),
    ] = False,
    demo: Demo = False,
) -> None:
    """Show a series exactly as it was known on a date."""
    with _errors(), _open(load_settings(), demo) as workspace:
        known = workspace.known_at(as_of.date(), allow_assumed_release=assume_release)
        view = known.series(target)
        spec = workspace.catalogue.series_spec(view.vintage.series_id)
        typer.echo(f"{target} as known on {as_of.date()}")
        typer.echo(f"  vintage     {view.vintage.vintage_id} of {view.vintage.series_id}")
        typer.echo(f"  known from  {view.vintage.known_from:%Y-%m-%d %H:%M} UTC")
        typer.echo(f"  measures    {view.vintage.definition_id} ({view.vintage.level_basis})")
        typer.echo(f"  evidence    {view.evidence}")
        typer.echo(f"  credit      {view.attribution}\n")
        values = view.values
        change = {"index": "12-month %", "level": "quarterly %", "rate": ""}[spec.measure]
        table = values.to_frame("value")
        if change:
            table[change] = comparable(values, spec.measure).round(2)
        typer.echo(table.tail(last).to_string(na_rep="missing"))


@data.command("verify")
def verify_command() -> None:
    """Compare stored series with the national statistics they claim to be."""
    with _errors():
        settings = load_settings()
        with (
            _open(settings, demo=False) as workspace,
            httpx.Client(timeout=60) as client,
        ):
            results = verify(workspace, _downloader(settings, workspace, client))
    for result in results:
        typer.echo(str(result))
    if any(r.outcome == "fail" for r in results):
        raise typer.Exit(1)


@data.command("rebuild")
def rebuild_command(demo: Demo = False) -> None:
    """Recreate the database from the raw files and check that nothing differs."""
    with _errors(), _open(load_settings(), demo) as workspace:
        fresh = workspace.data_dir / f"rebuild-{datetime.now(UTC):%Y%m%dT%H%M%S}.duckdb"
        with Store(fresh, workspace.licences) as store:
            _show(rebuild(workspace, store))
            same = store.table_hashes() == workspace.store.table_hashes()
    typer.echo("Identical to the current database." if same else "DIFFERENT from the current one.")
    typer.echo(f"Saved as {fresh.name}. The current database was not touched.")
    if not same:
        raise typer.Exit(1)


@data.command("report")
def report_command(
    output: Annotated[Path, typer.Argument(help="Markdown file to write")],
    demo: Demo = False,
) -> None:
    """Write the data quality report, with every warning."""
    with _errors(), _open(load_settings(), demo) as workspace:
        output.write_text(quality_report(workspace), encoding="utf-8")
    typer.echo(f"Wrote {output}")


@data.command("charts")
def charts_command(
    folder: Annotated[Path, typer.Argument(help="Folder for the PNG files")],
    as_of: Annotated[
        datetime | None,
        typer.Option("--as-of", formats=["%Y-%m-%d"], help="Default: now"),
    ] = None,
    demo: Demo = False,
) -> None:
    """Draw GDP growth, inflation, unemployment and GDP revisions, with source credits."""
    with _errors(), _open(load_settings(), demo) as workspace:
        moment = as_of.date() if as_of else datetime.now(UTC)
        for path in draw_charts(workspace, folder, moment):
            typer.echo(f"Wrote {path}")


if __name__ == "__main__":
    app()
