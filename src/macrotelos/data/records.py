"""The plain records that move between the parsers, the checks and the store."""

import hashlib
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

import numpy as np
import pandas as pd

from macrotelos.core.errors import MacroTelosError

KnownBasis = Literal["month_end_rule", "publisher", "self_captured", "assumed_lag"]
Outcome = Literal["pass", "note", "warn", "fail"]


@dataclass(frozen=True)
class Vintage:
    """One published version of one series.

    `values` has one row for every period from the first to the last. A period the source left out
    is NaN. `flags` holds the source's own status codes, unchanged.
    """

    series_id: str
    vintage_id: str
    issued_on: date
    known_from: datetime
    known_precision: Literal["timestamp", "day", "month"]
    known_basis: KnownBasis
    definition_id: str
    level_basis: str
    raw_sha256: str
    values: pd.Series
    flags: pd.Series
    history_status: Literal["full", "short"] = "full"

    @property
    def content_sha256(self) -> str:
        """Fingerprint of the figures. Ten significant digits, so float noise is not a change."""
        start = self.values.index[0].ordinal if len(self.values) else 0
        text = ",".join("" if np.isnan(v) else f"{v:.10g}" for v in self.values.to_numpy())
        return hashlib.sha256(f"{start}:{text}".encode()).hexdigest()


@dataclass(frozen=True)
class RuleResult:
    """The outcome of one check.

    `note` means something was found that the catalogue already explains or that is harmless.
    """

    rule: str
    outcome: Outcome
    detail: str = ""
    series_id: str | None = None
    vintage_id: str | None = None

    def __str__(self) -> str:
        where = " ".join(x for x in (self.series_id, self.vintage_id) if x)
        return f"{self.rule} {self.outcome}: {where + ': ' if where else ''}{self.detail}"


class ValidationFailedError(MacroTelosError):
    """At least one rule failed, so nothing from the download was stored."""

    def __init__(self, results: list[RuleResult]) -> None:
        self.results = results
        failures = [str(r) for r in results if r.outcome == "fail"]
        shown = "\n  ".join(failures[:10])
        more = f"\n  and {len(failures) - 10} more" if len(failures) > 10 else ""
        super().__init__(f"Nothing was stored. {len(failures)} failed checks:\n  {shown}{more}")
