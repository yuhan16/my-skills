"""Provider registry.

To add a source: implement a `SearchProvider` subclass and add it to `REGISTRY`.
Nothing else in the system needs to change.
"""
from __future__ import annotations

from .base import SearchProvider, ProviderError
from .arxiv import ArxivProvider
from .semantic_scholar import SemanticScholarProvider
from .openreview import OpenReviewProvider
from .dblp import DBLPProvider
from .crossref import CrossrefProvider
from .optional import SpringerProvider, IEEEProvider, GoogleScholarProvider

REGISTRY: dict[str, type[SearchProvider]] = {
    ArxivProvider.name: ArxivProvider,
    SemanticScholarProvider.name: SemanticScholarProvider,
    OpenReviewProvider.name: OpenReviewProvider,
    DBLPProvider.name: DBLPProvider,
    CrossrefProvider.name: CrossrefProvider,
    SpringerProvider.name: SpringerProvider,
    IEEEProvider.name: IEEEProvider,
    GoogleScholarProvider.name: GoogleScholarProvider,
}


def build_providers(names: list[str], config) -> list[SearchProvider]:
    """Instantiate the requested providers, skipping unknown ones."""
    out: list[SearchProvider] = []
    for n in names:
        cls = REGISTRY.get(n.strip())
        if cls is None:
            continue
        out.append(cls(config))
    return out


__all__ = ["SearchProvider", "ProviderError", "REGISTRY", "build_providers"]
