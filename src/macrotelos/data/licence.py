"""Licence policies, enforced in code.

Every source has a file in `policies/`. A permission that is missing means no, and nothing may be
downloaded, stored or used until a named person has signed the file.
"""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from macrotelos.core.errors import ConfigError, LicenceError

Permission = Literal["allow", "deny", "ask"]
Use = Literal["store", "redistribute", "estimate", "llm_use"]


class Policy(BaseModel):
    """What one source allows, who checked, and how politely we must ask."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str
    terms_url: str
    terms_last_updated: date | None = None
    terms_sha256: str | None = None
    reviewed_by: str | None = None
    reviewed_on: date | None = None
    store: Permission = "deny"
    redistribute: Permission = "deny"
    estimate: Permission = "deny"
    llm_use: Permission = "deny"
    attribution: str = Field(min_length=1)
    pass_on_credit: bool = False
    hosts: tuple[str, ...] = ()
    requires_contact: bool = False
    max_requests_per_hour: int = Field(default=20, ge=1)
    min_seconds_between_requests: float = Field(default=1.0, ge=0)
    notes: str = ""

    @model_validator(mode="after")
    def _review_is_not_older_than_the_terms(self) -> "Policy":
        reviewed, updated = self.reviewed_on, self.terms_last_updated
        if reviewed and updated and reviewed < updated:
            raise ValueError("the terms changed after this review, so it must be repeated")
        return self

    @property
    def signed(self) -> bool:
        """True once a named person has confirmed the live terms."""
        return bool(self.reviewed_by and self.reviewed_by.strip()) and self.reviewed_on is not None


class LicenceBook:
    """All policies, looked up by source."""

    def __init__(self, policies: dict[str, Policy]) -> None:
        self._policies = dict(policies)

    @classmethod
    def load(cls, folder: Path) -> "LicenceBook":
        """Read every policy file in a folder."""
        policies: dict[str, Policy] = {}
        for path in sorted(folder.glob("*.yaml")):
            try:
                policy = Policy.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
            except (ValidationError, yaml.YAMLError) as error:
                raise ConfigError(f"{path.name} is not a valid policy: {error}") from error
            if policy.source != path.stem:
                raise ConfigError(f"{path.name} describes {policy.source!r}; names must match")
            policies[policy.source] = policy
        return cls(policies)

    @property
    def sources(self) -> list[str]:
        return sorted(self._policies)

    def get(self, source: str) -> Policy:
        """Return a policy, or refuse if the source has none."""
        if source not in self._policies:
            raise LicenceError(f"There is no policy file for {source!r}, so it cannot be used.")
        return self._policies[source]

    def require(self, source: str, use: Use) -> Policy:
        """Return the policy if it is signed and allows this use. Otherwise refuse."""
        policy = self.get(source)
        if not policy.signed:
            raise LicenceError(
                f"Nobody has signed policies/{source}.yaml. Read {policy.terms_url}, check it "
                "against the file, then fill in reviewed_by and reviewed_on."
            )
        permission: Permission = getattr(policy, use)
        if permission != "allow":
            raise LicenceError(f"policies/{source}.yaml says {use}: {permission}.")
        return policy
