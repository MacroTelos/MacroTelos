"""The `macrotelos` command."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import httpx
import pandas as pd
import typer

from macrotelos.core.config import Settings, load_settings
from macrotelos.core.errors import MacroTelosError, NoVintageError
from macrotelos.core.periods import month_end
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
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.engine import MODELS, kind_of_target, make_for_dates
from macrotelos.forecasting.origins import origins_between
from macrotelos.forecasting.outcomes import MAIN_RULE, OutcomeBook, Rule
from macrotelos.forecasting.records import ForecastStore
from macrotelos.forecasting.scoreable import FIRST_YEAR, list_scoreable

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)
data = typer.Typer(no_args_is_help=True, help="Store and read every published version of a series.")
app.add_typer(data, name="data")
forecast = typer.Typer(no_args_is_help=True, help="Make forecasts for past dates and store them.")
app.add_typer(forecast, name="forecast")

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


def _forecast_file(workspace: Workspace) -> Path:
    return workspace.data_dir / "forecasts.duckdb"


@forecast.command("make")
def make_command(
    first: Annotated[datetime, typer.Option("--from", formats=["%Y-%m"], help="First month")],
    last: Annotated[datetime, typer.Option("--to", formats=["%Y-%m"], help="Last month")],
    benchmarks_only: Annotated[
        bool, typer.Option("--benchmarks-only", help="Leave out the models that estimate")
    ] = False,
    workers: Annotated[int, typer.Option(min=1, help="Dates to work on side by side")] = 1,
    demo: Demo = False,
) -> None:
    """Make every forecast at the end of each month, and store it.

    Each one uses only the editions known on that date. Monthly forecasts about January 2005 begin
    in January 2004, so start there for a full set. The benchmarks take seconds. The other models
    estimate again at every past month, and take a minute or more for each date.
    """
    with _errors(), _open(load_settings(), demo) as workspace:
        now = datetime.now(UTC)
        downloaded = workspace.store.summary()["retrieved_at"]
        if downloaded.empty:
            raise NoVintageError("Nothing is stored yet. Run `macrotelos data demo` first.")
        origins = origins_between(first.date(), last.date(), min(now, downloaded.min()))
        known = [workspace.known_at(origin) for origin in origins]
        models = BENCHMARKS if benchmarks_only else MODELS
        planned = refused = new = 0
        with ForecastStore(_forecast_file(workspace)) as store:
            # Stored date by date, so a run that is stopped keeps every date it finished.
            for made in make_for_dates(known, workspace.catalogue, now, models, workers):
                new += store.append(made)
                planned += len(made)
                refused += sum(f.status == "not_made" for f in made)
    typer.echo(f"{planned} forecasts planned from {len(origins)} dates.")
    typer.echo(f"  {planned - refused} made, {refused} not possible. The reasons are stored.")
    typer.echo(f"  {new} added. {planned - new} were already stored and are unchanged.")


@forecast.command("show")
def show_forecast_command(
    target: Annotated[str, typer.Argument(help="For example GBR.cpi")],
    made: Annotated[datetime, typer.Option("--made", formats=["%Y-%m"], help="Month made")],
    demo: Demo = False,
) -> None:
    """Show the stored forecasts of one target from one month, with their intervals."""
    with _errors(), _open(load_settings(), demo) as workspace:
        origin = month_end(made.year, made.month)
        with ForecastStore(_forecast_file(workspace)) as store:
            found = store.read(target, [origin])
        if not found:
            raise NoVintageError(f"No forecast of {target!r} made on {origin} is stored.")
    typer.echo(f"{target} as forecast on {origin}, in {found[0].unit}")
    typer.echo("  evidence    pseudo-real-time backtest. Not a forecast made in advance")
    typer.echo(f"  edition     {found[0].vintage_id or 'none'}")
    typer.echo(f"  credit      {found[0].credit or 'none'}\n")
    for f in found:
        head = f"{f.model:<16}{f.period:<9}{f.kind:<9}"
        if f.centre is None:
            typer.echo(f"{head}not made: {f.reason}")
        else:
            typer.echo(
                f"{head}{f.centre:7.2f}   80% {f.lower_80:6.2f} to {f.upper_80:6.2f}"
                f"   95% {f.lower_95:6.2f} to {f.upper_95:6.2f}"
            )


@forecast.command("scoreable")
def scoreable_command(
    rule: Annotated[Rule, typer.Option(help="What counts as the outcome")] = MAIN_RULE,
    reference: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m"], help="Edition used for `latest`. Default: the newest"),
    ] = None,
    reasons: Annotated[bool, typer.Option("--reasons", help="Also explain every gap")] = False,
    demo: Demo = False,
) -> None:
    """Count the stored forecasts that can be scored. This measures no accuracy."""
    with _errors(), _open(load_settings(), demo) as workspace:
        with ForecastStore(_forecast_file(workspace)) as store:
            stored = store.read()
        if not stored:
            raise NoVintageError("No forecasts are stored. Run `macrotelos forecast make` first.")
        books = _outcome_books(workspace)
        month = (
            pd.Period(reference, "M") if reference else max(b.last_month for b in books.values())
        )
        table = list_scoreable(stored, books, month, (rule,))
    typer.echo(f"Forecasts that can be scored, by period and horizon. Outcome: {rule}, {month}\n")
    counts = table.groupby(["era", "target", "model", "horizon"])["scoreable"].agg(["sum", "size"])
    counts["of"] = counts["sum"].astype(str) + "/" + counts["size"].astype(str)
    typer.echo(counts["of"].unstack("horizon").fillna("").to_string())
    if reasons:
        gaps = table[~table["scoreable"]]
        grouped = gaps.groupby(["target", "model", "horizon", "reason"])["period"]
        for (target, model, horizon, reason), periods in grouped:
            typer.echo(f"{target} {model} {horizon}: {', '.join(periods)}: {reason}")


def _outcome_books(workspace: Workspace) -> dict[str, OutcomeBook]:
    """Read every month-end edition from the first forecast onwards."""
    newest = pd.Period(workspace.store.summary()["last_issue"].max(), "M")
    months = pd.period_range(pd.Period(f"{FIRST_YEAR - 2}-01", "M"), newest)
    editions = {m: workspace.known_at(month_end(m.year, m.month)) for m in months}
    return {
        t.id: OutcomeBook(t.id, kind_of_target(workspace.catalogue, t)[1], editions)
        for t in workspace.catalogue.targets
    }


if __name__ == "__main__":
    app()
