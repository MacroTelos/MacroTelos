"""Download, parse, check and store, in that order. A failed check stores nothing."""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

import pandas as pd

from macrotelos.core.config import Settings
from macrotelos.core.errors import ConfigError
from macrotelos.data.catalogue import Catalogue, SeriesSpec, load_catalogue
from macrotelos.data.connectors import bls, oecd, ons
from macrotelos.data.download import Downloader
from macrotelos.data.information import InformationSet, information_set
from macrotelos.data.licence import LicenceBook
from macrotelos.data.raw import RawArchive, RawArtifact
from macrotelos.data.records import RuleResult, ValidationFailedError, Vintage
from macrotelos.data.store import Store
from macrotelos.data.validate import check_identity, check_vintages

Parser = Callable[[bytes, RawArtifact, Mapping[str, SeriesSpec]], list[Vintage]]
PARSERS: dict[str, Parser] = {oecd.PARSER: oecd.parse, ons.PARSER: ons.parse}


@dataclass
class IngestReport:
    """What one load added. `problems` holds warnings and notes, not passes."""

    added: int = 0
    already_stored: int = 0
    problems: list[RuleResult] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


class Workspace:
    """The catalogue, policies, raw archive and store that belong together."""

    def __init__(
        self, catalogue: Catalogue, licences: LicenceBook, data_dir: Path, store: Store
    ) -> None:
        self.catalogue = catalogue
        self.licences = licences
        self.data_dir = data_dir
        self.store = store
        self.archive = RawArchive(data_dir / "raw", licences)

    @classmethod
    def open(cls, settings: Settings) -> Self:
        licences = LicenceBook.load(settings.policies_dir)
        return cls(
            load_catalogue(settings.catalogue_file),
            licences,
            settings.data_dir,
            Store(settings.data_dir / "macrotelos.duckdb", licences),
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.store.close()

    def known_at(
        self, as_of: date | datetime, *, allow_assumed_release: bool = False
    ) -> InformationSet:
        """Return what was known at a date. See `information_set`."""
        return information_set(
            self.store,
            self.catalogue,
            self.licences,
            as_of,
            allow_assumed_release=allow_assumed_release,
        )


def ingest(
    workspace: Workspace, artifacts: Sequence[RawArtifact], store: Store | None = None
) -> IngestReport:
    """Parse, check and store saved responses as one unit.

    Raises ValidationFailedError and stores nothing if any rule fails. Loading the same responses
    again changes nothing.
    """
    store = store or workspace.store
    by_series: dict[str, list[Vintage]] = defaultdict(list)
    for artifact in artifacts:
        if artifact.parser not in PARSERS:
            raise ConfigError(f"No parser called {artifact.parser}")
        specs = workspace.catalogue.for_source(artifact.source)
        body = workspace.archive.read(artifact)
        for vintage in PARSERS[artifact.parser](body, artifact, specs):
            by_series[vintage.series_id].append(vintage)

    report = IngestReport()
    retrieved = {a.sha256: a.retrieved_at for a in artifacts}
    added: list[Vintage] = []
    results: list[RuleResult] = []
    for series_id, parsed in by_series.items():
        spec = workspace.catalogue.series_spec(series_id)
        fresh, rewritten = _new_only(store, parsed, retrieved, report)
        if not fresh and not rewritten:
            continue
        before = _previous(store, spec, fresh) if fresh else None
        checked, found = check_vintages(spec, fresh, before)
        added += checked
        results += found
        for vintage in rewritten:
            # Judge a rewritten edition on its own. Its neighbours are not its predecessor.
            checked, found = check_vintages(spec, [vintage], None)
            added += checked
            detail = "the source rewrote an edition we already hold; both are kept"
            results += [
                *found,
                RuleResult("V13", "warn", detail, series_id, vintage.vintage_id),
            ]

    if any(r.outcome == "fail" for r in results):
        raise ValidationFailedError(results)
    raw_of = {(v.series_id, v.vintage_id): v.raw_sha256 for v in added}
    store.append(
        artifacts,
        [workspace.catalogue.series_spec(s) for s in by_series],
        added,
        [(raw_of[r.series_id or "", r.vintage_id or ""], r) for r in results],
    )
    report.added = len(added)
    report.problems = [r for r in results if r.outcome != "pass"]
    return report


def _new_only(
    store: Store,
    parsed: list[Vintage],
    retrieved: Mapping[str, datetime],
    report: IngestReport,
) -> tuple[list[Vintage], list[Vintage]]:
    """Split vintages into ones never seen and ones whose figures changed after we stored them."""
    contents: dict[str, set[str]] = defaultdict(set)
    for record in store.vintages(parsed[0].series_id):
        contents[record.vintage_id.partition("@")[0]].add(record.content_sha256)
    fresh: list[Vintage] = []
    rewritten: list[Vintage] = []
    for vintage in sorted(parsed, key=lambda v: (v.issued_on, retrieved[v.raw_sha256])):
        seen = contents[vintage.vintage_id]
        content = vintage.content_sha256
        if content in seen:
            report.already_stored += 1
            continue
        if seen:
            moment = retrieved[vintage.raw_sha256]
            rewritten.append(
                replace(
                    vintage,
                    vintage_id=f"{vintage.vintage_id}@{moment.isoformat()}",
                    known_from=moment,
                    known_precision="timestamp",
                    known_basis="self_captured",
                )
            )
        else:
            fresh.append(vintage)
        seen.add(content)
    return fresh, rewritten


def _previous(store: Store, spec: SeriesSpec, fresh: list[Vintage]) -> Vintage | None:
    earlier = [r for r in store.vintages(spec.id) if r.issued_on < fresh[0].issued_on]
    return store.load(earlier[-1], spec.frequency) if earlier else None


def fetch(workspace: Workspace, downloader: Downloader, source: str) -> IngestReport:
    """Download one source and store it."""
    if source == "oecd":
        specs = workspace.catalogue.for_source("oecd").values()
        return ingest(
            workspace,
            [downloader.get("oecd", u, oecd.PARSER) for u in oecd.urls(specs)],
        )
    if source == "ons":
        return _fetch_ons(workspace, downloader)
    raise ConfigError(f"There is no connector for {source!r}. Choose oecd or ons.")


def _fetch_ons(workspace: Workspace, downloader: Downloader) -> IngestReport:
    """Fetch the current version and any earlier ones not yet saved. Old versions never change."""
    saved = {a.request: a for a in workspace.archive.artifacts() if a.source == "ons"}
    artifacts = []
    for code in workspace.catalogue.for_source("ons"):
        current = downloader.get("ons", ons.current_url(code), ons.PARSER)
        for url in ons.previous_urls(workspace.archive.read(current)):
            artifacts.append(saved.get(url) or downloader.get("ons", url, ons.PARSER))
        artifacts.append(current)
    return ingest(workspace, artifacts)


def rebuild(workspace: Workspace, store: Store) -> IngestReport:
    """Load every saved response into an empty store, in the order it was first fetched."""
    batches: dict[str, list[RawArtifact]] = defaultdict(list)
    for artifact in workspace.archive.artifacts():
        if artifact.purpose == "ingest":
            batches[f"{artifact.batch}|{artifact.source}"].append(artifact)
    total = IngestReport()
    for name, artifacts in batches.items():
        try:
            report = ingest(workspace, artifacts, store)
        except ValidationFailedError as error:
            total.skipped.append(f"{name}: {error}")
            continue
        total.added += report.added
        total.already_stored += report.already_stored
        total.problems += report.problems
    return total


def verify(workspace: Workspace, downloader: Downloader) -> list[RuleResult]:
    """V14: compare the latest vintage under each definition with its national series."""
    references: dict[str, pd.Series] = {}
    results = []
    for spec in workspace.catalogue.series:
        latest = {r.definition_id: r for r in workspace.store.vintages(spec.id)}
        for definition_id, record in latest.items():
            definition = workspace.catalogue.definition(definition_id)
            vintage = workspace.store.load(record, spec.frequency)
            if definition.reference and definition_id not in references:
                reference = definition.reference
                parser = {"ons": ons.PARSER, "bls": bls.PARSER}.get(reference.source)
                if parser is None:
                    raise ConfigError(f"No way to read references from {reference.source}")
                try:
                    saved = downloader.get(reference.source, reference.url, parser, "reference")
                except ConfigError as error:
                    # One source without a contact page must not stop the checks on the others.
                    detail = f"{definition_id} was not checked. {error}"
                    results.append(
                        RuleResult("V14", "warn", detail, record.series_id, record.vintage_id)
                    )
                    continue
                body = workspace.archive.read(saved)
                references[definition_id] = (
                    bls.observations(body)
                    if reference.source == "bls"
                    else ons.observations(body, spec.frequency)
                )
            starts = [
                pd.Period(s.history_from, freq=spec.frequency)
                for t in workspace.catalogue.targets
                for s in t.segments
                if s.series == spec.id and t.definition == definition_id and s.history_from
            ]
            results.append(
                check_identity(
                    spec,
                    definition,
                    vintage,
                    references.get(definition_id, pd.Series(dtype=float)),
                    min(starts) if starts else None,
                )
            )
    return results
