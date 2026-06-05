"""Semantic Scholar provider. Free; optional API key raises rate limits.

This is the richest single source for bibliometrics: citation counts,
influential-citation counts, references, fields of study, venue, and (when
`--extra embeddings` isn't desired) precomputed SPECTER embeddings.
"""
from __future__ import annotations

from ..models import Author, Paper
from .base import SearchProvider

FIELDS = ",".join([
    "paperId", "externalIds", "title", "abstract", "year", "venue",
    "publicationVenue", "citationCount", "influentialCitationCount",
    "referenceCount", "fieldsOfStudy", "authors.name", "authors.authorId",
    "openAccessPdf", "publicationDate",
])


class SemanticScholarProvider(SearchProvider):
    name = "semantic_scholar"
    label = "Semantic Scholar"
    min_interval = 1.1  # ~1 req/s unauthenticated
    SEARCH = "https://api.semanticscholar.org/graph/v1/paper/search"

    def _headers(self) -> dict:
        if self.config.semantic_scholar_api_key:
            return {"x-api-key": self.config.semantic_scholar_api_key}
        return {}

    def available(self) -> bool:
        return True  # works without a key, just slower

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        params = {"query": query, "limit": min(limit, 100), "fields": FIELDS}
        resp = self._get(self.SEARCH, params=params, headers=self._headers(),
                         timeout=30)
        data = resp.json().get("data", []) or []
        papers: list[Paper] = []
        for d in data:
            papers.append(self._to_paper(d))
        return papers

    def _to_paper(self, d: dict) -> Paper:
        ext = d.get("externalIds") or {}
        authors = [Author(name=a.get("name", ""), author_id=a.get("authorId"))
                   for a in (d.get("authors") or [])]
        venue = d.get("venue") or ""
        pub_venue = d.get("publicationVenue") or {}
        if not venue and isinstance(pub_venue, dict):
            venue = pub_venue.get("name", "") or ""
        pdf = (d.get("openAccessPdf") or {}).get("url")
        external = {}
        if d.get("paperId"):
            external["S2"] = d["paperId"]
        for k in ("DBLP", "ArXiv", "DOI", "MAG", "ACL", "PubMed"):
            if ext.get(k):
                external[k] = str(ext[k])
        return Paper(
            title=d.get("title", ""),
            authors=authors,
            abstract=d.get("abstract") or "",
            year=d.get("year"),
            venue=venue or None,
            doi=ext.get("DOI"),
            arxiv_id=ext.get("ArXiv"),
            url=(f"https://www.semanticscholar.org/paper/{d['paperId']}"
                 if d.get("paperId") else None),
            pdf_url=pdf,
            citation_count=d.get("citationCount"),
            influential_citation_count=d.get("influentialCitationCount"),
            reference_count=d.get("referenceCount"),
            fields_of_study=d.get("fieldsOfStudy") or [],
            published=d.get("publicationDate"),
            sources=[self.name],
            external_ids=external,
        )
