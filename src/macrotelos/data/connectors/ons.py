"""ONS time series: one JSON file per published version.

The list of earlier versions shows when each was *replaced*. The date a version was published is
`releaseDate` inside its own file, written in UTC, so it must be read in UK time to get the day.
"""

import json
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from macrotelos.core.periods import Frequency, end_of_day, ordinals
from macrotelos.data.catalogue import SeriesSpec
from macrotelos.data.connectors.common import failure, fill_gaps
from macrotelos.data.raw import RawArtifact
from macrotelos.data.records import Vintage

PARSER = "ons_timeseries/1"
SITE = "https://www.ons.gov.uk"
_FOLDERS = {"D7BT": "/economy/inflationandpriceindices/timeseries/d7bt/mm23"}
_UK = ZoneInfo("Europe/London")
_NAMES = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
_MONTHS = {name: f"{i:02d}" for i, name in enumerate(_NAMES, 1)}


def current_url(code: str) -> str:
    """Address of the version now in force."""
    return f"{SITE}{_FOLDERS[code]}/data"


def previous_urls(body: bytes) -> list[str]:
    """Addresses of every earlier version listed in the current file."""
    return [f"{SITE}{v['uri']}/data" for v in _load(body).get("versions", [])]


def release_day(body: bytes) -> date:
    """The day this version was published, in UK time."""
    text = str(_load(body)["description"]["releaseDate"])
    return datetime.fromisoformat(text).astimezone(_UK).date()


def parse(body: bytes, artifact: RawArtifact, specs: Mapping[str, SeriesSpec]) -> list[Vintage]:
    """Read one version. Raises ValidationFailedError if its shape is not as expected."""
    code = str(_load(body)["description"].get("cdid", "")).upper()
    if code not in specs:
        raise failure("V01", f"unexpected series {code!r}")
    spec = specs[code]
    values = observations(body, spec.frequency)
    issued_on = release_day(body)
    span = spec.span_on(issued_on)
    return [
        Vintage(
            series_id=spec.id,
            vintage_id=f"rel:{issued_on.isoformat()}",
            issued_on=issued_on,
            known_from=min(end_of_day(issued_on), artifact.retrieved_at),
            known_precision="day",
            known_basis="publisher",
            definition_id=span.definition,
            level_basis=span.level_basis,
            raw_sha256=artifact.sha256,
            values=values,
            flags=pd.Series("", index=values.index, dtype=object),
        )
    ]


def observations(body: bytes, frequency: Frequency) -> pd.Series:
    """Read the figures of one frequency, with an empty row for any period left out."""
    rows = _load(body).get("months" if frequency == "M" else "quarters") or []
    if not rows:
        raise failure("V01", f"no {frequency} figures in the file")
    try:
        labels = pd.Series([_label(str(r["date"]), frequency) for r in rows])
        values = pd.Series([float(r["value"]) for r in rows])
        numbers = pd.Series(ordinals(labels, frequency))
    except (KeyError, ValueError) as error:
        raise failure("V01", f"unreadable figure: {error}") from error
    order = numbers.argsort()
    numbers, values = numbers[order], values[order]
    if numbers.duplicated().any():
        raise failure("V02", "a period appears twice")
    return fill_gaps(numbers, values, None, frequency)[0]


def _label(text: str, frequency: Frequency) -> str:
    """Turn `2005 MAR` into `2005-03`, and `2005 Q1` into `2005-Q1`."""
    year, part = text.split()
    return f"{year}-{_MONTHS[part.upper()[:3]] if frequency == 'M' else part}"


def _load(body: bytes) -> dict[str, Any]:
    try:
        content = json.loads(body)
        content["description"]["releaseDate"]
    except (ValueError, KeyError, TypeError) as error:
        raise failure("V01", f"not an ONS time series file: {error!r}") from error
    return dict(content)
