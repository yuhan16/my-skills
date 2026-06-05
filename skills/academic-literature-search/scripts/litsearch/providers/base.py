"""Provider abstraction layer.

Adding a new academic source = subclass `SearchProvider`, implement `search()`,
register it in `providers/__init__.py`. Everything downstream (cache, ranking,
notes) operates on the canonical `Paper`, so new providers need zero changes
elsewhere.

The base class centralizes the boring-but-important parts: a shared session,
polite User-Agent, retry/backoff, and a per-provider minimum request interval
so we stay friendly with public APIs.
"""
from __future__ import annotations

import abc
import logging
import time
from typing import Optional

import requests

from ..models import Paper

log = logging.getLogger("litsearch.providers")

USER_AGENT = (
    "litsearch/0.1 (academic-literature-search skill; "
    "+https://github.com/local/litsearch)"
)


class ProviderError(RuntimeError):
    pass


class SearchProvider(abc.ABC):
    """Base class for all search sources."""

    #: short, stable identifier used in CLI flags and Paper.sources
    name: str = "base"
    #: human-readable label
    label: str = "Base Provider"
    #: minimum seconds between requests to this provider
    min_interval: float = 1.0
    #: whether this provider needs a key/credential to function
    requires_key: bool = False

    def __init__(self, config, session: Optional[requests.Session] = None):
        self.config = config
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self._last_request = 0.0

    # ---- subclass contract ------------------------------------------------
    @abc.abstractmethod
    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        """Return up to `limit` normalized papers for the query."""

    def available(self) -> bool:
        """Whether this provider can run (e.g. has its key). Default: yes."""
        return True

    # ---- shared HTTP helpers ---------------------------------------------
    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_request = time.monotonic()

    def _get(self, url: str, *, params: dict | None = None,
             headers: dict | None = None, timeout: int = 30,
             retries: int = 3) -> requests.Response:
        last_exc: Optional[Exception] = None
        for attempt in range(retries):
            self._throttle()
            try:
                resp = self.session.get(url, params=params, headers=headers,
                                        timeout=timeout)
                if resp.status_code == 429 or 500 <= resp.status_code < 600:
                    wait = min(2 ** attempt, 8)
                    log.warning("%s: HTTP %s, backing off %ss",
                                self.name, resp.status_code, wait)
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp
            except requests.RequestException as e:  # network hiccup
                last_exc = e
                wait = min(2 ** attempt, 8)
                log.warning("%s: %s (attempt %d), retrying in %ss",
                            self.name, e, attempt + 1, wait)
                time.sleep(wait)
        raise ProviderError(f"{self.name}: request failed: {last_exc}")
