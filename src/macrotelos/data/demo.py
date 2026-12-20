"""Build a workspace from synthetic files, through exactly the same steps as real ones."""

from datetime import UTC, datetime
from pathlib import Path

from macrotelos.data.catalogue import Catalogue
from macrotelos.data.connectors import oecd, ons
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import IngestReport, Workspace, ingest
from macrotelos.data.store import Store
from macrotelos.data.synthetic import SOURCE, SyntheticWorld, synthetic_catalogue

RETRIEVED = datetime(2026, 12, 20, 12, tzinfo=UTC)


def open_demo(
    catalogue: Catalogue,
    licences: LicenceBook,
    data_dir: Path,
    *,
    in_memory: bool = False,
) -> Workspace:
    """Open the demonstration workspace, which lives apart from any real data."""
    store = Store(":memory:" if in_memory else data_dir / "macrotelos.duckdb", licences)
    return Workspace(synthetic_catalogue(catalogue), licences, data_dir, store)


def load_demo(
    workspace: Workspace, world: SyntheticWorld, retrieved_at: datetime = RETRIEVED
) -> IngestReport:
    """Save the synthetic files as if they had been downloaded, then check and store them."""
    batch = retrieved_at.isoformat()
    files = [(oecd.PARSER, name, body) for name, body in world.oecd_files().items()]
    files += [(ons.PARSER, f"v{i}", body) for i, body in enumerate(world.ons_files(), 1)]
    artifacts = [
        workspace.archive.save(
            body,
            source=SOURCE,
            parser=parser,
            request=f"synthetic://{parser}/{name}",
            retrieved_at=retrieved_at,
            batch=batch,
        )
        for parser, name, body in files
    ]
    return ingest(workspace, artifacts)
