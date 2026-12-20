"""OECD revisions database: one CSV file holds every monthly edition of a measure."""

import io
from collections import defaultdict
from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd

from macrotelos.core.periods import end_of_day, ordinals
from macrotelos.data.catalogue import SeriesSpec, edition_end
from macrotelos.data.connectors.common import failure, fill_gaps
from macrotelos.data.raw import RawArtifact
from macrotelos.data.records import Vintage

PARSER = "oecd_stes/1"
KNOWN_FLAGS = frozenset({"A", "E", "B"})

_URL = (
    "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES_REVISIONS@DF_STES_REVISIONS,/"
    "{areas}.{frequency}.{measure}...?startPeriod=1955-01&format=csvfile"
)
_COLUMNS = tuple("REF_AREA FREQ MEASURE EDITION TIME_PERIOD OBS_VALUE OBS_STATUS".split())


def urls(specs: Iterable[SeriesSpec]) -> list[str]:
    """Return one address per measure, asking for all areas together to keep requests few."""
    areas: dict[tuple[str, str], list[str]] = defaultdict(list)
    for spec in specs:
        area, frequency, measure = spec.source_key.split(".")
        areas[frequency, measure].append(area)
    return [
        _URL.format(areas="+".join(sorted(a)), frequency=f, measure=m)
        for (f, m), a in sorted(areas.items())
    ]


def parse(body: bytes, artifact: RawArtifact, specs: Mapping[str, SeriesSpec]) -> list[Vintage]:
    """Read one response. Raises ValidationFailedError if its shape or codes are not as expected.

    `specs` maps source keys such as `GBR.M.CP` to catalogue entries.
    """
    table = _read(body)
    keys = table["REF_AREA"] + "." + table["FREQ"] + "." + table["MEASURE"]
    unknown = sorted(set(keys) - set(specs))
    if unknown:
        raise failure("V01", f"unexpected series {unknown[:5]}")
    vintages: list[Vintage] = []
    for key, rows in table.groupby(keys, sort=True):
        vintages += _series(rows, specs[str(key)], artifact)
    return vintages


def _read(body: bytes) -> pd.DataFrame:
    try:
        table = pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False, encoding="utf-8")
    except (ValueError, UnicodeDecodeError) as error:
        raise failure("V01", f"not a CSV file: {error}") from error
    missing = [c for c in _COLUMNS if c not in table.columns]
    if missing:
        raise failure("V01", f"missing columns {missing}")
    if table.empty:
        raise failure("V01", "the file has no rows")
    flags = set(table["OBS_STATUS"]) - KNOWN_FLAGS
    if flags:
        raise failure("V04", f"unknown status flags {sorted(flags)}")
    return table


def _series(rows: pd.DataFrame, spec: SeriesSpec, artifact: RawArtifact) -> list[Vintage]:
    try:
        numbers = ordinals(rows["TIME_PERIOD"], spec.frequency)
        issued = {e: edition_end(e) for e in rows["EDITION"].unique()}
    except ValueError as error:
        raise failure("V01", str(error), spec.id) from error
    values = pd.to_numeric(rows["OBS_VALUE"], errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise failure("V03", "a published value is empty or not a number", spec.id)
    frame = pd.DataFrame(
        {
            "edition": rows["EDITION"].to_numpy(),
            "period": numbers,
            "value": values,
            "flag": rows["OBS_STATUS"].to_numpy(),
        }
    ).sort_values(["edition", "period"], ignore_index=True)
    repeats = frame.duplicated(["edition", "period"])
    if repeats.any():
        first = frame[repeats].iloc[0]
        raise failure(
            "V02",
            f"{int(repeats.sum())} repeated keys, first in {first.edition}",
            spec.id,
        )

    vintages = []
    for edition, block in frame.groupby("edition", sort=True):
        issued_on = issued[str(edition)]
        span = spec.span_on(issued_on)
        # Month end is the safe date for a past edition. For the current one, we saw it earlier.
        safe = end_of_day(issued_on)
        captured = artifact.retrieved_at < safe
        values_, flags_ = fill_gaps(block["period"], block["value"], block["flag"], spec.frequency)
        vintages.append(
            Vintage(
                series_id=spec.id,
                vintage_id=f"ed:{edition}",
                issued_on=issued_on,
                known_from=artifact.retrieved_at if captured else safe,
                known_precision="timestamp" if captured else "month",
                known_basis="self_captured" if captured else "month_end_rule",
                definition_id=span.definition,
                level_basis=span.level_basis,
                raw_sha256=artifact.sha256,
                values=values_,
                flags=flags_,
            )
        )
    return vintages
