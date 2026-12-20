import dataclasses
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from matplotlib.figure import Figure

from macrotelos.data.charts import draw_charts
from macrotelos.data.connectors import oecd
from macrotelos.data.information import InformationSet
from macrotelos.data.pipeline import Workspace, ingest
from macrotelos.data.synthetic import SyntheticWorld
from tests.conftest import NOW

NAMES = ["gdp-growth.png", "inflation.png", "unemployment.png", "gdp-revisions.png"]


def test_every_chart_is_drawn_and_repeatable(full_demo: Workspace, tmp_path: Path) -> None:
    first = draw_charts(full_demo, tmp_path / "a", date(2026, 12, 20))
    second = draw_charts(full_demo, tmp_path / "b", date(2026, 12, 20))
    assert [p.name for p in first] == NAMES
    for one, two in zip(first, second, strict=True):
        assert one.read_bytes().startswith(b"\x89PNG")
        assert one.read_bytes() == two.read_bytes()


def test_charts_say_what_is_synthetic_and_what_is_missing(
    full_demo: Workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written: list[str] = []
    original = Figure.text

    def record(self: Figure, x: float, y: float, s: str, **style: Any) -> Any:
        written.append(s)
        return original(self, x, y, s, **style)

    monkeypatch.setattr(Figure, "text", record)
    draw_charts(full_demo, tmp_path, date(2026, 12, 20))
    assert sum(s.startswith("SYNTHETIC, NOT REAL") for s in written) == len(NAMES)
    assert sum("Not real statistics (accessed on 20 December 2026)" in s for s in written) == 4
    assert sum("no US figure for October 2025" in s for s in written) == 2

    written.clear()
    draw_charts(full_demo, tmp_path, date(2019, 12, 31))
    assert not any("no US figure" in s for s in written)


def test_uk_prices_are_split_when_ons_is_missing(small: Workspace, tmp_path: Path) -> None:
    """Without ONS there is no current UK CPI. The chart still draws, and joins no indices."""
    world = SyntheticWorld(first_edition="2018-03", last_edition="2019-12")
    saved = [
        small.archive.save(
            body, source="synthetic", parser=oecd.PARSER, request=f"t://{n}", retrieved_at=NOW
        )
        for n, body in world.oecd_files().items()
    ]
    ingest(small, saved)
    assert "GBR.cpi" not in small.known_at(date(2019, 12, 31)).targets
    assert len(draw_charts(small, tmp_path / "out", date(2019, 12, 31))) == len(NAMES)


def test_no_chart_text_leaves_the_picture(
    full_demo: Workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A source credit that is cut off does not count as a credit."""
    drawn: list[Figure] = []
    save = Figure.savefig

    def keep(self: Figure, *place: Any, **style: Any) -> None:
        drawn.append(self)
        save(self, *place, **style)

    monkeypatch.setattr(Figure, "savefig", keep)
    long = 'OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer, '
    real = (
        f"{long}https://data-explorer.oecd.org",
        ("Source: Office for National Statistics licensed under the Open Government Licence v.3.0"),
    )
    original = InformationSet.series

    def with_real_credit(self: InformationSet, target: str) -> Any:
        return dataclasses.replace(original(self, target), attribution=real[target == "GBR.cpi"])

    monkeypatch.setattr(InformationSet, "series", with_real_credit)
    draw_charts(full_demo, tmp_path, date(2026, 12, 20))
    assert len(drawn) == len(NAMES)
    assert any("Office for National Statistics" in t.get_text() for t in drawn[1].texts)
    for figure in drawn:
        figure.draw_without_rendering()  # Measure at the figure's own resolution.
        for text in figure.texts:
            box = text.get_window_extent()
            assert box.x0 >= 0, text.get_text()
            assert box.x1 <= figure.bbox.x1, text.get_text()
            assert box.y0 >= 0, text.get_text()
