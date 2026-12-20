"""Polite downloads: licence first, published limits respected, raw bytes saved before parsing."""

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

import httpx

from macrotelos import __version__
from macrotelos.core.errors import (
    ConfigError,
    LicenceError,
    SourceBlockedError,
    SourceError,
)
from macrotelos.data.licence import LicenceBook, Policy
from macrotelos.data.raw import RawArchive, RawArtifact

_RETRY = (429, 503)
_MAX_ATTEMPTS = 3
_LONGEST_WAIT = 120.0


def _now() -> datetime:
    return datetime.now(UTC)


class Downloader:
    """Fetches from sources whose policy is signed. `clock` and `sleep` can be replaced in tests."""

    def __init__(
        self,
        client: httpx.Client,
        archive: RawArchive,
        licences: LicenceBook,
        contact_url: str | None = None,
        *,
        clock: Callable[[], datetime] = _now,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._archive = archive
        self._licences = licences
        self._contact_url = contact_url
        self._clock = clock
        self._sleep = sleep
        self._sent: dict[str, list[datetime]] = {}
        self.batch = clock().isoformat()

    def get(
        self,
        source: str,
        url: str,
        parser: str,
        purpose: Literal["ingest", "reference"] = "ingest",
    ) -> RawArtifact:
        """Download one address and save it. Raises before any request if the policy forbids it."""
        policy = self._licences.require(source, "store")
        _check_host(url, policy)
        headers = {"User-Agent": self._user_agent(policy), "Accept-Encoding": "gzip"}
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            self._wait_for_turn(policy)
            try:
                response = self._client.get(url, headers=headers, follow_redirects=True)
            except httpx.HTTPError as error:
                raise SourceError(f"{source} could not be reached: {error}") from error
            if response.status_code not in _RETRY or attempt == _MAX_ATTEMPTS:
                break
            self._sleep(_retry_after(response))
        _check_host(str(response.url), policy)
        _check_answer(source, response)
        return self._archive.save(
            response.content,
            source=source,
            parser=parser,
            request=url,
            retrieved_at=self._clock(),
            http_status=response.status_code,
            media_type=response.headers.get("content-type", ""),
            batch=self.batch,
            purpose=purpose,
        )

    def _user_agent(self, policy: Policy) -> str:
        agent = f"economic-data-client/{__version__}"
        if not policy.requires_contact:
            return agent
        if not self._contact_url:
            raise ConfigError(
                f"{policy.source} asks automated tools to say who runs them. Set "
                "MACROTELOS_CONTACT_URL to a web page that describes your use. The address must "
                "not contain your name, username or email."
            )
        return f"{agent} (+{self._contact_url})"

    def _wait_for_turn(self, policy: Policy) -> None:
        if policy.source not in self._sent:
            # Files saved by earlier runs count towards the limit too.
            earlier = [a for a in self._archive.artifacts() if a.source == policy.source]
            self._sent[policy.source] = [a.retrieved_at for a in earlier]
        sent = self._sent[policy.source]
        now = self._clock()
        if sum(t > now - timedelta(hours=1) for t in sent) >= policy.max_requests_per_hour:
            raise LicenceError(
                f"This would pass our limit of {policy.max_requests_per_hour} requests an hour to "
                f"{policy.source}. Try again later."
            )
        if sent:
            gap = policy.min_seconds_between_requests - (now - sent[-1]).total_seconds()
            if gap > 0:
                self._sleep(gap)
        sent.append(self._clock())


def _check_host(url: str, policy: Policy) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in policy.hosts:
        raise SourceError(f"{parts.hostname} is not an approved address for {policy.source}.")


def _retry_after(response: httpx.Response) -> float:
    """Seconds the source asked us to wait. Gives up if it asks for more than two minutes."""
    try:
        seconds = float(response.headers.get("retry-after", "30"))
    except ValueError:
        seconds = 30.0
    if seconds > _LONGEST_WAIT:
        raise SourceBlockedError(f"The source asked us to wait {seconds:.0f} seconds. Try later.")
    return max(seconds, 1.0)


def _check_answer(source: str, response: httpx.Response) -> None:
    if response.status_code in (401, 403, 429):
        raise SourceBlockedError(
            f"{source} refused the request (HTTP {response.status_code}). "
            "This is a block, not a change in the data."
        )
    if response.status_code != 200:
        raise SourceError(f"{source} answered with HTTP {response.status_code}.")
    if "html" in response.headers.get("content-type", "").lower():
        raise SourceBlockedError(
            f"{source} sent a web page instead of data, which usually means a robot check."
        )
