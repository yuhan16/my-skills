"""OpenReview provider. Free. Covers ICLR/NeurIPS/COLM/etc. submissions.

OpenReview has two API generations. API v2 (`api2.openreview.net`) serves recent
venues; v1 (`api.openreview.net`) serves older ones. We query v2's note search
and fall back to v1 so coverage spans both eras.
"""
from __future__ import annotations

from ..models import Author, Paper
from .base import SearchProvider


class OpenReviewProvider(SearchProvider):
    name = "openreview"
    label = "OpenReview"
    min_interval = 1.0
    V2 = "https://api2.openreview.net/notes/search"
    V1 = "https://api.openreview.net/notes/search"

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        papers: list[Paper] = []
        seen: set[str] = set()
        for endpoint in (self.V2, self.V1):
            try:
                resp = self._get(endpoint, params={
                    "term": query, "limit": min(limit, 50),
                    "content": "all", "type": "terms", "source": "forum",
                }, timeout=30)
            except Exception:
                continue
            for note in resp.json().get("notes", []) or []:
                p = self._to_paper(note)
                if p and p.title and p.title not in seen:
                    seen.add(p.title)
                    papers.append(p)
            if len(papers) >= limit:
                break
        return papers[:limit]

    @staticmethod
    def _val(content: dict, key: str):
        v = content.get(key)
        if isinstance(v, dict):  # API v2 wraps values: {"value": ...}
            return v.get("value")
        return v

    def _to_paper(self, note: dict):
        content = note.get("content") or {}
        title = self._val(content, "title") or ""
        if not title:
            return None
        raw_authors = self._val(content, "authors") or []
        if isinstance(raw_authors, str):
            raw_authors = [raw_authors]
        authors = [Author(name=a) for a in raw_authors]
        abstract = self._val(content, "abstract") or ""
        venue = self._val(content, "venue") or self._val(content, "venueid") or "OpenReview"
        year = None
        if isinstance(venue, str):
            for tok in venue.replace("/", " ").split():
                if tok.isdigit() and len(tok) == 4:
                    year = int(tok)
                    break
        forum = note.get("forum") or note.get("id")
        pdf = self._val(content, "pdf")
        pdf_url = (f"https://openreview.net{pdf}" if isinstance(pdf, str)
                   and pdf.startswith("/") else pdf)
        return Paper(
            title=title,
            authors=authors,
            abstract=abstract if isinstance(abstract, str) else "",
            year=year,
            venue=venue if isinstance(venue, str) else "OpenReview",
            url=f"https://openreview.net/forum?id={forum}" if forum else None,
            pdf_url=pdf_url,
            sources=[self.name],
            external_ids={"OpenReview": forum} if forum else {},
        )
