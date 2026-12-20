"""US Bureau of Labor Statistics, used only to check the identity of OECD's US series."""

import json

import pandas as pd

from macrotelos.core.periods import ordinals
from macrotelos.data.connectors.common import failure, fill_gaps

PARSER = "bls_timeseries/1"


def observations(body: bytes) -> pd.Series:
    """Read monthly figures. BLS prints `-` for a month that was never collected."""
    try:
        rows = [
            r
            for r in json.loads(body)["Results"]["series"][0]["data"]
            if r["period"] != "M13" and r["value"] != "-"  # M13 is the annual average
        ]
        labels = pd.Series([f"{r['year']}-{r['period'][1:]}" for r in rows])
        values = pd.Series([float(r["value"]) for r in rows])
        numbers = pd.Series(ordinals(labels, "M"))
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise failure("V01", f"not a BLS time series file: {error!r}") from error
    if numbers.empty:
        raise failure("V01", "the BLS file has no figures")
    order = numbers.argsort()
    return fill_gaps(numbers[order], values[order], None, "M")[0]
