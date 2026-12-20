"""Charts of the stored data. Every chart states its vintage and carries its source credit."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from macrotelos.data.catalogue import Measure
from macrotelos.data.information import InformationSet, SeriesView
from macrotelos.data.pipeline import Workspace
from macrotelos.data.revisions import first_and_latest
from macrotelos.data.validate import comparable

# Colour follows the country in every chart. The pair is safe for colour-blind readers.
COLOURS = {"USA": "#257de0", "GBR": "#f47230"}
NAMES = {"USA": "United States", "GBR": "United Kingdom"}
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
START = 2000
GROWTH_LIMIT = 3.0  # percent. Quarters past this, in 2020 and 2021, are labelled instead


@dataclass(frozen=True)
class Line:
    """One line on a chart. `faint` marks a different definition from the main line."""

    area: str
    label: str
    values: pd.Series
    faint: bool = False


def draw_charts(workspace: Workspace, folder: Path, as_of: date | datetime) -> list[Path]:
    """Write every chart as a PNG, using only what was known at `as_of`."""
    known = workspace.known_at(as_of)
    charts: dict[str, Callable[[Workspace, InformationSet], Figure]] = {
        "gdp-growth": _growth,
        "inflation": _inflation,
        "unemployment": _unemployment,
        "gdp-revisions": _revisions,
    }
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, draw in charts.items():
        path = folder / f"{name}.png"
        # No software name or date in the file, so the same data gives the same bytes.
        draw(workspace, known).savefig(path, dpi=160, metadata={"Software": None})
        written.append(path)
    return written


def _growth(workspace: Workspace, known: InformationSet) -> Figure:
    figure = _figure(
        "Real GDP growth",
        "Change on the previous quarter, %, seasonally adjusted. Bars past the edge are labelled.",
        _credit(workspace, known.series("USA.gdp"), known.series("GBR.gdp")),
    )
    panels: Sequence[Axes] = figure.subplots(2, 1, sharex=True, sharey=True)
    for axes, area in zip(panels, ("USA", "GBR"), strict=True):
        values = _since(comparable(known.series(f"{area}.gdp").values, "level"))
        _style(axes)
        axes.bar(_years(values), values, width=0.19, color=COLOURS[area])
        axes.axhline(0, color=MUTED, linewidth=0.8)
        axes.set_ylim(-GROWTH_LIMIT, GROWTH_LIMIT)
        axes.set_title(NAMES[area], loc="left", fontsize=11, color=INK)
        cut = values[values.abs() > GROWTH_LIMIT]
        if not cut.empty:
            text = "\n".join(f"{p.year} Q{p.quarter}: {_signed(v)}" for p, v in _items(cut))
            axes.annotate(
                text,
                (float(_years(cut)[0]) - 0.5, GROWTH_LIMIT * 0.92),
                ha="right",
                va="top",
                fontsize=9,
                color=MUTED,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 2},
            )
    return figure


def _inflation(workspace: Workspace, known: InformationSet) -> Figure:
    lines = [Line("USA", "US CPI", _rate(known, "USA.cpi", "index"))]
    note = ""
    if "GBR.cpi" in known.targets:
        uk = known.series("GBR.cpi")
        lines.append(Line("GBR", "UK CPI", _rate(known, "GBR.cpi", "index")))
    else:
        uk, uk_lines = _uk_prices_without_ons(workspace, known)
        lines += uk_lines
        note = " UK CPI after March 2018 needs ONS data, which is not loaded."
    figure = _figure(
        "Consumer price inflation",
        f"Change over 12 months, %.{note}\n"
        + _gap_note(
            known, "USA.cpi", "The source has no US figure for {}. Rates that need it are blank."
        ),
        _credit(workspace, known.series("USA.cpi"), uk),
    )
    _lines(figure.subplots(), lines)
    return figure


def _uk_prices_without_ons(
    workspace: Workspace, known: InformationSet
) -> tuple[SeriesView, list[Line]]:
    """UK CPI from its last OECD edition, and the CPIH that OECD has shown since, kept apart."""
    target = next(t for t in workspace.catalogue.targets if t.id == "GBR.cpi")
    segment = target.segments[0]
    last = workspace.known_at(segment.issued_to or known.as_of).series(target.id)
    lines = [Line("GBR", "UK CPI", _since(comparable(last.values, "index")))]
    newest = workspace.store.latest_known(segment.series, known.as_of)
    if newest is not None and newest.definition_id != target.definition:
        values = comparable(workspace.store.values(newest, "M"), "index")
        shared = lines[0].values.dropna().index[-1]
        later = _since(values)
        label = f"UK {newest.definition_id.split('.')[1]}, a different index"
        lines.append(Line("GBR", label, later[later.index >= shared], faint=True))
    return last, lines


def _unemployment(workspace: Workspace, known: InformationSet) -> Figure:
    figure = _figure(
        "Unemployment rate",
        "% of the labour force aged 16 and over, seasonally adjusted. "
        "The UK figure is a three-month average.\n"
        + _gap_note(known, "USA.unemployment", "The source has no US figure for {}."),
        _credit(workspace, known.series("USA.unemployment"), known.series("GBR.unemployment")),
    )
    lines = [Line(a, NAMES[a], _rate(known, f"{a}.unemployment", "rate")) for a in ("USA", "GBR")]
    axes = figure.subplots()
    _lines(axes, lines)
    axes.set_ylim(bottom=0)
    return figure


def _revisions(workspace: Workspace, known: InformationSet) -> Figure:
    figure = _figure(
        "How GDP growth was revised",
        "Change on the previous quarter, %. Grey: first estimate. Colour: latest estimate.",
        _credit(workspace, known.series("USA.gdp"), known.series("GBR.gdp")),
    )
    panels: Sequence[Axes] = figure.subplots(2, 1, sharex=True, sharey=True)
    for axes, area in zip(panels, ("USA", "GBR"), strict=True):
        table = revision_table(workspace, known, f"{area}.gdp").loc["2005Q1":"2019Q4"]
        years = _years(table["first"])
        _style(axes)
        axes.axhline(0, color=MUTED, linewidth=0.8)
        axes.vlines(years, table["first"], table["latest"], color="#b9b9b9", linewidth=1.5)
        axes.plot(years, table["first"], "o", color="#8a8a8a", markersize=4, label="First")
        axes.plot(years, table["latest"], "o", color=COLOURS[area], markersize=5, label="Latest")
        axes.set_title(NAMES[area], loc="left", fontsize=11, color=INK)
        axes.legend(
            loc="lower right", ncols=2, frameon=False, fontsize=9, labelcolor=MUTED, handlelength=1
        )
    return figure


def revision_table(workspace: Workspace, known: InformationSet, target: str) -> pd.DataFrame:
    """First and latest growth estimates of a target, from every vintage known by then."""
    vintage = known.series(target).vintage
    spec = workspace.catalogue.series_spec(vintage.series_id)
    records = [r for r in workspace.store.vintages(spec.id) if r.known_from <= known.as_of]
    values = (workspace.store.values(r, spec.frequency) for r in records)
    return first_and_latest(values, spec.measure)


def _gap_note(known: InformationSet, target: str, text: str) -> str:
    """Fill in `text` with the months that have no figure, or return nothing if there are none."""
    values = _since(known.series(target).values)
    gaps = [p.strftime("%B %Y") for p in pd.PeriodIndex(values.index[values.isna()])]
    return text.format(", ".join(gaps)) if gaps else ""


def _rate(known: InformationSet, target: str, measure: Measure) -> pd.Series:
    return _since(comparable(known.series(target).values, measure))


def _since(values: pd.Series) -> pd.Series:
    return values[pd.PeriodIndex(values.index).year >= START]


def _years(values: pd.Series) -> "np.ndarray[tuple[int], np.dtype[np.float64]]":
    """Place each period at its middle, as a decimal year."""
    index = pd.PeriodIndex(values.index)
    middle = index.start_time + (index.end_time - index.start_time) / 2
    return np.asarray(middle.year + (middle.day_of_year - 1) / 365.25, dtype=float)


def _items(values: pd.Series) -> list[tuple[pd.Period, float]]:
    return list(zip(pd.PeriodIndex(values.index), values.tolist(), strict=True))


def _signed(value: float) -> str:
    return f"{value:+.1f}%".replace("-", "\N{MINUS SIGN}")


def _credit(workspace: Workspace, usa: SeriesView, gbr: SeriesView) -> str:
    """Say where the figures came from, when we fetched them and which editions they are."""
    fetched = workspace.store.summary().set_index("series_id")["retrieved_at"]
    sources: dict[str, str] = {}
    for view in (usa, gbr):
        seen = pd.Timestamp(fetched[view.vintage.series_id])
        sources[view.attribution.rstrip(".")] = f"{seen.day} {seen:%B %Y}"
    credit = "\n".join(f"{name} (accessed on {day})." for name, day in sources.items())
    issued = [f"{v.vintage.issued_on:%B %Y}" for v in (usa, gbr)]
    editions = issued[0] if len(set(issued)) == 1 else f"US {issued[0]}, UK {issued[1]}"
    return f"{credit}\nEdition: {editions}. Chart: MacroTelos."


def _figure(title: str, subtitle: str, credit: str) -> Figure:
    if "SYNTHETIC" in credit:
        title = f"SYNTHETIC, NOT REAL: {title}"
    bottom = 0.02 + 0.025 * (credit.count("\n") + 1)
    figure = Figure(figsize=(9, 5.6), facecolor="white", layout="constrained")
    figure.get_layout_engine().set(rect=(0.01, bottom, 0.98, 0.85 - bottom))  # type: ignore[union-attr, call-arg]
    figure.text(0.02, 0.95, title, fontsize=15, weight="bold", color=INK)
    figure.text(0.02, 0.93, subtitle, fontsize=10, color=MUTED, va="top", linespacing=1.5)
    figure.text(0.02, 0.02, credit, fontsize=7, color=MUTED, linespacing=1.4)
    return figure


def _style(axes: Axes) -> None:
    axes.grid(axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.spines[:].set_visible(False)
    axes.tick_params(colors=MUTED, length=0, labelsize=9)


def _lines(axes: Axes, lines: Sequence[Line]) -> None:
    """Draw lines, named in the legend. Final values are printed only where they do not collide."""
    _style(axes)
    axes.axhline(0, color=MUTED, linewidth=0.8)
    for line in lines:
        years = _years(line.values)
        style = {"color": COLOURS[line.area], "linewidth": 2.0, "alpha": 0.5 if line.faint else 1}
        axes.plot(years, line.values, label=line.label, solid_capstyle="round", **style)  # type: ignore[arg-type]
    ends = [(float(_years(s)[-1]), float(s.iloc[-1])) for s in (x.values.dropna() for x in lines)]
    low, high = axes.get_ylim()
    for year, value in ends:
        near = [v for y, v in ends if abs(y - year) < 1 and abs(v - value) < (high - low) / 30]
        if len(near) == 1 and year > max(y for y, _ in ends) - 1:
            axes.annotate(f" {value:.1f}", (year, value), va="center", fontsize=9, color=INK)
    axes.legend(loc="upper left", ncols=len(lines), frameon=False, fontsize=10, labelcolor=INK)
