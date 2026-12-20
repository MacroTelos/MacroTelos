"""The raw archive: every response is saved, byte for byte, before anything reads it."""

import gzip
import hashlib
import json
import os
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from macrotelos.core.errors import IntegrityError
from macrotelos.data.licence import LicenceBook

_SECRET_WORDS = (
    "key",
    "token",
    "secret",
    "password",
    "auth",
    "email",
    "contact",
    "user",
)


@dataclass(frozen=True)
class RawArtifact:
    """Description of one saved response. `batch` groups the files fetched together."""

    sha256: str
    source: str
    parser: str
    purpose: Literal["ingest", "reference"]
    request: str
    retrieved_at: datetime
    http_status: int
    media_type: str
    batch: str


def redact(url: str) -> str:
    """Remove logins and any query value whose name suggests a credential or contact detail."""
    parts = urlsplit(url)
    host = parts.netloc.rpartition("@")[2]
    query = [
        (k, "REDACTED" if any(w in k.lower() for w in _SECRET_WORDS) else v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit((parts.scheme, host, parts.path, urlencode(query), ""))


class RawArchive:
    """Compressed responses named by their SHA-256 fingerprint, each with a small JSON record."""

    def __init__(self, folder: Path, licences: LicenceBook) -> None:
        self._folder = folder
        self._licences = licences

    def save(
        self,
        body: bytes,
        *,
        source: str,
        parser: str,
        request: str,
        retrieved_at: datetime,
        http_status: int = 200,
        media_type: str = "",
        batch: str = "",
        purpose: Literal["ingest", "reference"] = "ingest",
    ) -> RawArtifact:
        """Save a response and return its record. Identical bytes keep their first record."""
        self._licences.require(source, "store")
        sha = hashlib.sha256(body).hexdigest()
        record = self._path(source, sha).with_suffix(".json")
        if record.exists():
            return _read_record(record)
        artifact = RawArtifact(
            sha256=sha,
            source=source,
            parser=parser,
            purpose=purpose,
            request=redact(request),
            retrieved_at=retrieved_at,
            http_status=http_status,
            media_type=media_type,
            batch=batch or retrieved_at.isoformat(),
        )
        record.parent.mkdir(parents=True, exist_ok=True)
        _write(self._path(source, sha), gzip.compress(body, mtime=0))
        fields = asdict(artifact) | {"retrieved_at": retrieved_at.isoformat()}
        _write(record, json.dumps(fields, indent=1, sort_keys=True).encode())
        return artifact

    def read(self, artifact: RawArtifact) -> bytes:
        """Return the original bytes, after checking that they still match the fingerprint."""
        try:
            body = gzip.decompress(self._path(artifact.source, artifact.sha256).read_bytes())
        except (OSError, EOFError) as error:
            raise IntegrityError(f"Raw file {artifact.sha256} cannot be read: {error}") from error
        if hashlib.sha256(body).hexdigest() != artifact.sha256:
            raise IntegrityError(f"Raw file {artifact.sha256} has been altered.")
        return body

    def artifacts(self) -> list[RawArtifact]:
        """Return every saved record, oldest first."""
        records = [_read_record(p) for p in self._folder.glob("*/*/*.json")]
        return sorted(records, key=lambda a: (a.retrieved_at, a.sha256))

    def _path(self, source: str, sha: str) -> Path:
        return self._folder / source / sha[:2] / f"{sha}.gz"


def _read_record(path: Path) -> RawArtifact:
    fields = json.loads(path.read_text(encoding="utf-8"))
    artifact = RawArtifact(**fields)
    return replace(artifact, retrieved_at=datetime.fromisoformat(fields["retrieved_at"]))


def _write(path: Path, content: bytes) -> None:
    """Write through a temporary file, so an interrupted run never leaves half a file."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, path)
