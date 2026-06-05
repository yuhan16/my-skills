"""DBLP provider. Free. Authoritative CS bibliographic metadata & venues."""
from __future__ import annotations

from ..models import Author, Paper
from .base import SearchProvider


class DBLPProvider(SearchProvider):
    name = "dblp"
    label = "DBLP"
    min_interval = 1.5
    API = "https://dblp.org/search/publ/api"

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        params = {"q": query, "format": "json", "h": min(limit, 100)}
        resp = self._get(self.API, params=params, timeout=30)
        hits = (resp.json().get("result", {}).get("hits", {}).get("hit", [])) or []
        papers: list[Paper] = []
        for h in hits:
            info = h.get("info", {})
            papers.append(self._to_paper(info))
        return papers

    def _to_paper(self, info: dict) -> Paper:
        a = info.get("authors", {}).get("author", []) if info.get("authors") else []
        if isinstance(a, dict):
            a = [a]
        authors = []
        for au in a:
            name = au.get("text") if isinstance(au, dict) else str(au)
            pid = au.get("@pid") if isinstance(au, dict) else None
            authors.append(Author(name=name or "", author_id=pid))
        year = info.get("year")
        try:
            year = int(year) if year else None
        except (TypeError, ValueError):
            year = None
        return Paper(
            title=info.get("title", ""),
            authors=authors,
            year=year,
            venue=info.get("venue"),
            doi=info.get("doi"),
            url=info.get("ee") or info.get("url"),
            published=info.get("year"),
            sources=[self.name],
            external_ids={"DBLP": info.get("key")} if info.get("key") else {},
        )
