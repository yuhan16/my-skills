"""Canonical data model shared across providers, cache, ranking, and notes.

Every provider normalizes its raw API response into a `Paper`. Keeping one
canonical shape is what makes the provider layer pluggable: the rest of the
system never sees source-specific fields.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional


def _clean(s: Optional[str]) -> str:
    if not s:
        return ""
    # collapse whitespace/newlines that arXiv & co. love to insert
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Author:
    name: str
    author_id: Optional[str] = None  # provider-scoped id (e.g. S2 authorId)
    affiliation: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Paper:
    """A normalized academic paper record.

    Identity: we dedup on the first available of doi -> arxiv_id -> a content
    hash of (normalized title + first author + year). `key` is the stable slug
    used for cache primary keys and Obsidian filenames.
    """

    title: str
    authors: list[Author] = field(default_factory=list)
    abstract: str = ""
    year: Optional[int] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None

    # bibliometrics (best-effort; not all providers supply them)
    citation_count: Optional[int] = None
    influential_citation_count: Optional[int] = None
    reference_count: Optional[int] = None
    fields_of_study: list[str] = field(default_factory=list)

    # provenance & freshness
    sources: list[str] = field(default_factory=list)  # which providers returned this
    external_ids: dict[str, str] = field(default_factory=dict)  # {"S2": "...", "DBLP": "..."}
    published: Optional[str] = None  # ISO date string if known
    updated: Optional[str] = None

    # ranking scratch space (populated by ranking.py, not persisted as truth)
    scores: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.title = _clean(self.title)
        self.abstract = _clean(self.abstract)
        if self.arxiv_id:
            self.arxiv_id = self.arxiv_id.replace("arXiv:", "").strip()
        if self.doi:
            self.doi = self.doi.lower().strip()
            self.doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", self.doi)

    # ---- identity ---------------------------------------------------------
    @property
    def dedup_id(self) -> str:
        if self.doi:
            return f"doi:{self.doi}"
        if self.arxiv_id:
            return f"arxiv:{self.arxiv_id}"
        return f"hash:{self._content_hash()}"

    def identifier_keys(self) -> list[str]:
        """All strong identifiers for this work, across types.

        Two records that share ANY of these refer to the same paper, even if one
        carries a DOI and the other only an arXiv id. Used for cross-source
        deduplication so we don't keep parallel copies of the same work.
        """
        keys: list[str] = []
        if self.doi:
            keys.append(f"doi:{self.doi}")
        if self.arxiv_id:
            keys.append(f"arxiv:{self.arxiv_id}")
        for k, v in self.external_ids.items():
            if k in ("DOI", "ArXiv", "arXiv") and v:
                prefix = "doi" if k == "DOI" else "arxiv"
                keys.append(f"{prefix}:{str(v).lower()}")
        # de-dup while preserving order
        seen = set()
        out = []
        for k in keys:
            if k not in seen:
                seen.add(k)
                out.append(k)
        return out or [self.dedup_id]

    def _content_hash(self) -> str:
        first_author = self.authors[0].name.lower() if self.authors else ""
        norm_title = re.sub(r"[^a-z0-9]+", " ", self.title.lower()).strip()
        basis = f"{norm_title}|{first_author}|{self.year or ''}"
        return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]

    @property
    def key(self) -> str:
        """Filesystem-/cache-safe slug, stable across runs."""
        first_author = ""
        for a in self.authors:
            parts = a.name.split()
            if parts:
                first_author = parts[-1].lower()
                break
        norm = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        norm = "-".join(norm.split("-")[:8])
        year = self.year or "n.d."
        slug = f"{first_author}-{year}-{norm}".strip("-")
        return slug or self._content_hash()

    # ---- text used for embeddings / lexical match -------------------------
    def search_text(self) -> str:
        return f"{self.title}. {self.abstract}".strip()

    # ---- (de)serialization ------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Paper":
        authors = [Author(**a) if isinstance(a, dict) else Author(name=str(a))
                   for a in d.get("authors", [])]
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        payload = {k: v for k, v in d.items() if k in known}
        payload["authors"] = authors
        return cls(**payload)

    def merge(self, other: "Paper") -> "Paper":
        """Combine two records for the same work (e.g. arXiv + S2).

        Prefer non-empty values; take the max of bibliometric counts; union
        sources and external ids. `self` wins ties.
        """
        def pick(a, b):
            return a if a not in (None, "", [], {}) else b

        self.title = pick(self.title, other.title)
        self.abstract = pick(self.abstract, other.abstract)
        self.year = pick(self.year, other.year)
        self.venue = pick(self.venue, other.venue)
        self.doi = pick(self.doi, other.doi)
        self.arxiv_id = pick(self.arxiv_id, other.arxiv_id)
        self.url = pick(self.url, other.url)
        self.pdf_url = pick(self.pdf_url, other.pdf_url)
        self.published = pick(self.published, other.published)
        self.updated = pick(self.updated, other.updated)
        if len(other.authors) > len(self.authors):
            self.authors = other.authors
        if not self.fields_of_study:
            self.fields_of_study = other.fields_of_study

        for attr in ("citation_count", "influential_citation_count", "reference_count"):
            a, b = getattr(self, attr), getattr(other, attr)
            vals = [v for v in (a, b) if v is not None]
            setattr(self, attr, max(vals) if vals else None)

        self.sources = sorted(set(self.sources) | set(other.sources))
        merged_ids = dict(other.external_ids)
        merged_ids.update(self.external_ids)
        self.external_ids = merged_ids
        return self


def papers_to_json(papers: list[Paper], indent: int | None = 2) -> str:
    return json.dumps([p.to_dict() for p in papers], indent=indent, ensure_ascii=False)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
