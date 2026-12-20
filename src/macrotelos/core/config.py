"""Where files live, and the few settings a user can change through the environment."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from macrotelos.core.errors import ConfigError


@dataclass(frozen=True)
class Settings:
    """Folders and contact details for one run."""

    root: Path
    data_dir: Path
    contact_url: str | None = None

    @property
    def catalogue_file(self) -> Path:
        return self.root / "catalogue" / "series.yaml"

    @property
    def policies_dir(self) -> Path:
        return self.root / "policies"


def load_settings(environ: Mapping[str, str] | None = None, start: Path | None = None) -> Settings:
    """Read settings from the environment and find the project folder.

    `MACROTELOS_ROOT`, `MACROTELOS_DATA_DIR` and `MACROTELOS_CONTACT_URL` are optional. Without a
    root, the nearest parent folder that holds the series catalogue is used.
    """
    env = os.environ if environ is None else environ
    if env.get("MACROTELOS_ROOT"):
        root = Path(env["MACROTELOS_ROOT"])
    else:
        here = (start or Path.cwd()).resolve()
        found = [p for p in (here, *here.parents) if (p / "catalogue" / "series.yaml").is_file()]
        if not found:
            raise ConfigError(
                "Cannot find catalogue/series.yaml. Run this from the MacroTelos folder, "
                "or set MACROTELOS_ROOT."
            )
        root = found[0]
    contact = env.get("MACROTELOS_CONTACT_URL") or None
    if contact is not None:
        check_contact_url(contact)
    data_dir = Path(env["MACROTELOS_DATA_DIR"]) if env.get("MACROTELOS_DATA_DIR") else root / "data"
    return Settings(root=root, data_dir=data_dir, contact_url=contact)


def check_contact_url(contact: str) -> None:
    """Accept a web page only. ONS asks automated tools not to send a name, username or email.

    The code can spot an email address. It cannot spot a name or username, so the person who sets
    the address has to check that.
    """
    parts = urlsplit(contact)
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in contact:
        raise ConfigError(
            "MACROTELOS_CONTACT_URL must be the address of a web page that describes your use. It "
            "must not contain your name, username or email."
        )
    if not contact.isascii() or any(c in contact for c in " <>()\r\n"):
        raise ConfigError("MACROTELOS_CONTACT_URL contains characters that a header cannot carry.")
