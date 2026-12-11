"""Crossref provider. Free. DOI-centric metadata across nearly all publishers.

This is how we surface Nature, Science, Springer, IEEE, ACM, etc. without each
needing its own paid API: Crossref indexes their DOIs, titles, authors, venues,
and (often) reference/citation counts. Pass `--filter` venue terms in the query
to bias toward a publisher. Uses the polite pool via `mailto`.
"""
from __future__ import annotations

from ..models import Author, Paper
from .base import SearchProvider


class CrossrefProvider(SearchProvider):
    name = "crossref"
    label = "Crossref"
    min_interval = 1.0
    API = "https://api.crossref.org/works"

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        params = {
            "query.bibliographic": query,
            "rows": min(limit, 100),
            "select": ("DOI,title,author,issued,container-title,abstract,"
                       "is-referenced-by-count,references-count,subject,URL,type"),
            "mailto": self.config.contact_email,
        }
        venue_filter = kwargs.get("venue")
        if venue_filter:
            params["query.container-title"] = venue_filter
        resp = self._get(self.API, params=params, timeout=30)
        items = resp.json().get("message", {}).get("items", []) or []
        return [self._to_paper(it) for it in items]

    def _to_paper(self, it: dict) -> Paper:
        title = (it.get("title") or [""])[0]
        container = (it.get("container-title") or [None])
        venue = container[0] if container else None
        authors = []
        for a in it.get("author", []) or []:
            name = " ".join(x for x in [a.get("given"), a.get("family")] if x)
            aff = None
            if a.get("affiliation"):
                aff = "; ".join(x.get("name", "") for x in a["affiliation"])
            authors.append(Author(name=name or a.get("name", ""), affiliation=aff or None))
        year = None
        issued = it.get("issued", {}).get("date-parts", [[None]])
        if issued and issued[0] and issued[0][0]:
            year = issued[0][0]
        abstract = it.get("abstract", "") or ""
        # Crossref abstracts are JATS XML; strip tags crudely
        if abstract:
            import re
            abstract = re.sub(r"<[^>]+>", " ", abstract)
        return Paper(
            title=title,
            authors=authors,
            abstract=abstract,
            year=year,
            venue=venue,
            doi=it.get("DOI"),
            url=it.get("URL"),
            citation_count=it.get("is-referenced-by-count"),
            reference_count=it.get("references-count"),
            fields_of_study=it.get("subject") or [],
            sources=[self.name],
            external_ids={"DOI": it.get("DOI")} if it.get("DOI") else {},
        )
