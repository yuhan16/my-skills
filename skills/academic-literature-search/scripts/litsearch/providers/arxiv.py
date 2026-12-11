"""arXiv provider (Atom API). Free, no key. Great for CS/ML/math preprints."""
from __future__ import annotations

import feedparser

from ..models import Author, Paper
from .base import SearchProvider


class ArxivProvider(SearchProvider):
    name = "arxiv"
    label = "arXiv"
    min_interval = 3.0  # arXiv asks for ~1 request / 3s
    API = "http://export.arxiv.org/api/query"

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": min(limit, 100),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        resp = self._get(self.API, params=params, timeout=30)
        feed = feedparser.parse(resp.text)
        papers: list[Paper] = []
        for e in feed.entries:
            arxiv_id = e.get("id", "").rsplit("/abs/", 1)[-1]
            arxiv_id = arxiv_id.split("v")[0] if "v" in arxiv_id else arxiv_id
            authors = [Author(name=a.get("name", "")) for a in e.get("authors", [])]
            pdf = next((l.get("href") for l in e.get("links", [])
                        if l.get("type") == "application/pdf"), None)
            published = e.get("published")
            year = None
            if published and len(published) >= 4 and published[:4].isdigit():
                year = int(published[:4])
            doi = e.get("arxiv_doi")
            cats = [t.get("term") for t in e.get("tags", []) if t.get("term")]
            papers.append(Paper(
                title=e.get("title", ""),
                authors=authors,
                abstract=e.get("summary", ""),
                year=year,
                venue="arXiv",
                doi=doi,
                arxiv_id=arxiv_id,
                url=e.get("id"),
                pdf_url=pdf,
                published=published,
                updated=e.get("updated"),
                fields_of_study=cats,
                sources=[self.name],
                external_ids={"arXiv": arxiv_id} if arxiv_id else {},
            ))
        return papers
