"""Made-up data in the exact shape of the real files, for tests and for the demonstration.

Every figure is random. The files copy the known faults of the real sources, at their real dates, so
the checks have something to find. Nothing here is, or is based on, a published statistic.
"""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from macrotelos.data.catalogue import Catalogue

SOURCE = "synthetic"
_PREFIX = "synthetic."
_HEADER = (
    "DATAFLOW,REF_AREA,FREQ,MEASURE,UNIT_MEASURE,ACTIVITY,EDITION,TIME_PERIOD,OBS_VALUE,"
    "OBS_STATUS,UNIT_MULT,DECIMALS,BASE_PER\n"
)
_MEASURES = {"GDP": "Q.B1GQ_Q", "CPI": "M.CP", "UNEMP": "M.UNEMP"}
_UK = ZoneInfo("Europe/London")
Floats = npt.NDArray[np.float64]
Builder = Callable[[pd.Period], pd.Series]


@dataclass(frozen=True)
class SyntheticWorld:
    """A small invented economy. The same seed always gives the same files."""

    seed: int = 20261220
    first_year: int = 1960
    first_edition: str = "1999-02"
    last_edition: str = "2026-12"

    def oecd_files(self) -> dict[str, bytes]:
        """Return one CSV file per measure, each holding every monthly edition."""
        return {
            "GDP": self._file("GDP", [("GBR", self._uk_gdp), ("USA", self._us_gdp)]),
            "CPI": self._file("CPI", [("GBR", self._uk_prices), ("USA", self._us_prices)]),
            "UNEMP": self._file("UNEMP", [("GBR", self._uk_jobless), ("USA", self._us_jobless)]),
        }

    def ons_files(self, first: str = "2015-12") -> list[bytes]:
        """Return one JSON file per version of the UK price index, oldest first."""
        files: list[bytes] = []
        listed: list[dict[str, str]] = []
        folder = "/economy/inflationandpriceindices/timeseries/d7bt/mm23"
        for month in pd.period_range(first, self.last_edition, freq="M"):
            # Midnight in the UK, written in UTC. In summer that is 23:00 the day before.
            midnight = datetime.combine(month.start_time.date() + timedelta(days=15), time())
            stamp = midnight.replace(tzinfo=_UK).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            if files:
                uri = f"{folder}/previous/v{len(files)}"
                listed.append({"uri": uri, "updateDate": stamp, "label": f"v{len(files)}"})
            index = self._price_index("CPI")
            index = index[(index.index >= pd.Period("1988-01", "M")) & (index.index < month)]
            months = [
                {"date": p.strftime("%Y %b").upper(), "value": f"{v:.1f}"}
                for p, v in zip(pd.PeriodIndex(index.index), index.tolist(), strict=True)
            ]
            about = {
                "title": "SYNTHETIC, NOT REAL",
                "cdid": "D7BT",
                "releaseDate": stamp,
            }
            body = {"description": about, "months": months, "versions": list(listed)}
            files.append(json.dumps(body).encode())
        return files

    # One function per series: given an edition month, return what it contains.

    def _us_prices(self, edition: pd.Period) -> pd.Series:
        index = self._price_index("US")
        base = 0.92 if edition >= pd.Period("2018-10", "M") else 1.0
        kept = index[index.index <= edition - 2] * base
        return kept.drop(pd.Period("2025-10", "M"), errors="ignore").round(4)

    def _uk_prices(self, edition: pd.Period) -> pd.Series:
        if edition < pd.Period("2007-03", "M"):
            name = "RPI"
        else:
            name = "CPI" if edition < pd.Period("2018-06", "M") else "CPIH"
        index = self._price_index(name)
        return index[index.index <= edition - 2].round(4)

    def _us_jobless(self, edition: pd.Period) -> pd.Series:
        rate = self._jobless_rate(1)
        kept = rate[rate.index <= edition - 1]
        return kept.drop(pd.Period("2025-10", "M"), errors="ignore")

    def _uk_jobless(self, edition: pd.Period) -> pd.Series:
        lag = 6 if edition == pd.Period("2011-11", "M") else 4
        rate = self._jobless_rate(2)
        return rate[rate.index <= edition - lag]

    def _us_gdp(self, edition: pd.Period) -> pd.Series:
        short = edition == pd.Period("2009-08", "M")
        return self._output(3, edition, 4.0, "1995-Q1" if short else None)

    def _uk_gdp(self, edition: pd.Period) -> pd.Series:
        short = edition == pd.Period("2013-07", "M")
        scale = 4.0 if edition < pd.Period("2002-09", "M") else 1.0
        return self._output(4, edition, scale, "1997-Q1" if short else None)

    def _months(self) -> pd.PeriodIndex:
        return pd.period_range(f"{self.first_year}-01", self.last_edition, freq="M")

    def _price_index(self, name: str) -> pd.Series:
        months = self._months()
        key = {"US": 10, "RPI": 11, "CPI": 11, "CPIH": 11}[name]
        steps = np.random.default_rng([self.seed, key]).normal(0.0025, 0.002, len(months))
        season = 0.001 * np.sin(2 * np.pi * np.asarray(months.month) / 12)
        # From 1988 each UK index grows at its own pace. Before that they share one history.
        extra = {"US": 0.0, "RPI": 0.0009, "CPI": 0.0, "CPIH": 0.0003}[name]
        steps = steps + season + np.where(np.asarray(months.year) >= 1988, extra, 0.0)
        level = np.exp(np.cumsum(steps))
        anchor = level[np.asarray(months.year) == 2015]
        return pd.Series(100 * level / (anchor.mean() if len(anchor) else level[-1]), index=months)

    def _jobless_rate(self, key: int) -> pd.Series:
        months = self._months()
        shocks = np.random.default_rng([self.seed, key]).normal(0, 0.12, len(months))
        rate = np.empty(len(months))
        level = 6.0
        for i, shock in enumerate(shocks):
            level = 6.0 + 0.985 * (level - 6.0) + float(shock)
            rate[i] = min(max(level, 1.0), 15.0)
        return pd.Series(rate, index=months).round(1)

    def _output(self, key: int, edition: pd.Period, scale: float, start: str | None) -> pd.Series:
        """Real output. Early estimates of growth are wrong, and improve over later editions."""
        last = (edition - 2).asfreq("Q")
        if last.end_time > (edition - 2).end_time:
            last = last - 1
        quarters = pd.period_range(f"{self.first_year}-Q1", last, freq="Q")
        random = np.random.default_rng([self.seed, key])
        growth = random.normal(0.006, 0.006, 400)[: len(quarters)]
        error = np.random.default_rng([self.seed, key, 1]).normal(0, 0.003, 400)[: len(quarters)]
        age = edition.ordinal - np.asarray(quarters.asfreq("M", "E").asi8)
        level: Floats = 250_000 * np.exp(np.cumsum(growth + error * np.exp(-age / 12)))
        series = pd.Series((scale * level).round(0), index=quarters)
        return series if start is None else series[quarters >= pd.Period(start, "Q")]

    def _file(self, measure: str, areas: list[tuple[str, Builder]]) -> bytes:
        lines = [_HEADER]
        for area, build in areas:
            for edition in pd.period_range(self.first_edition, self.last_edition, freq="M"):
                lines.extend(_rows(area, _MEASURES[measure], edition, build(edition)))
        return "".join(lines).encode()


def _rows(area: str, measure: str, edition: pd.Period, values: pd.Series) -> Iterator[str]:
    frequency, code = measure.split(".")
    index = pd.PeriodIndex(values.index)
    labels = [f"{p.year}-Q{p.quarter}" if frequency == "Q" else str(p) for p in index]
    start = f"SYNTHETIC,{area},{frequency},{code},X,_T,{edition.strftime('%Y%m')},"
    for label, value in zip(labels, values.tolist(), strict=True):
        yield f"{start}{label},{value:.10g},A,0,0,\n"


def synthetic_catalogue(catalogue: Catalogue) -> Catalogue:
    """Copy the real catalogue under names that cannot be mistaken for real series."""
    series = tuple(
        s.model_copy(update={"id": _PREFIX + s.id, "source": SOURCE}) for s in catalogue.series
    )
    targets = tuple(
        t.model_copy(
            update={
                "segments": tuple(
                    g.model_copy(update={"series": _PREFIX + g.series}) for g in t.segments
                )
            }
        )
        for t in catalogue.targets
    )
    definitions = tuple(d.model_copy(update={"reference": None}) for d in catalogue.definitions)
    return Catalogue(definitions=definitions, series=series, targets=targets)
