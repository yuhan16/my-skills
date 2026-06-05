"""Optional providers that need credentials or are otherwise fragile.

These are wired into the registry but `available()` returns False unless the
prerequisite (an API key, or an extra dependency) is present. That keeps the
default experience zero-config while making expansion a one-liner.

- SpringerProvider : Springer Nature Open Access Meta API (free key required).
                     Also a path to Nature-family metadata.
- IEEEProvider     : IEEE Xplore Metadata API (key required; institutional).
- GoogleScholarProvider : no official API. Uses the third-party `scholarly`
                     package if installed. Off by default, brittle, rate-limited
                     /CAPTCHA-prone. Use sparingly and respect ToS.
"""
from __future__ import annotations

from ..models import Author, Paper
from .base import SearchProvider


class SpringerProvider(SearchProvider):
    name = "springer"
    label = "Springer Nature"
    min_interval = 1.0
    requires_key = True
    API = "https://api.springernature.com/meta/v2/json"

    def available(self) -> bool:
        return bool(self.config.springer_api_key)

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        if not self.available():
            return []
        params = {"q": query, "p": min(limit, 50),
                  "api_key": self.config.springer_api_key}
        resp = self._get(self.API, params=params, timeout=30)
        records = resp.json().get("records", []) or []
        papers = []
        for r in records:
            authors = [Author(name=c.get("creator", ""))
                       for c in r.get("creators", [])]
            year = None
            if r.get("publicationDate", "")[:4].isdigit():
                year = int(r["publicationDate"][:4])
            papers.append(Paper(
                title=r.get("title", ""),
                authors=authors,
                abstract=r.get("abstract", "") or "",
                year=year,
                venue=r.get("publicationName"),
                doi=r.get("doi"),
                url=r.get("url", [{}])[0].get("value") if r.get("url") else None,
                published=r.get("publicationDate"),
                sources=[self.name],
                external_ids={"DOI": r.get("doi")} if r.get("doi") else {},
            ))
        return papers


class IEEEProvider(SearchProvider):
    name = "ieee"
    label = "IEEE Xplore"
    min_interval = 1.0
    requires_key = True
    API = "https://ieeexploreapi.ieee.org/api/v1/search/articles"

    def available(self) -> bool:
        return bool(self.config.ieee_api_key)

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        if not self.available():
            return []
        params = {"querytext": query, "max_records": min(limit, 50),
                  "apikey": self.config.ieee_api_key, "format": "json"}
        resp = self._get(self.API, params=params, timeout=30)
        articles = resp.json().get("articles", []) or []
        papers = []
        for a in articles:
            authors = [Author(name=au.get("full_name", ""))
                       for au in a.get("authors", {}).get("authors", [])]
            year = a.get("publication_year")
            try:
                year = int(year) if year else None
            except (TypeError, ValueError):
                year = None
            papers.append(Paper(
                title=a.get("title", ""),
                authors=authors,
                abstract=a.get("abstract", "") or "",
                year=year,
                venue=a.get("publication_title"),
                doi=a.get("doi"),
                url=a.get("html_url"),
                citation_count=a.get("citing_paper_count"),
                sources=[self.name],
                external_ids={"DOI": a.get("doi")} if a.get("doi") else {},
            ))
        return papers


class GoogleScholarProvider(SearchProvider):
    name = "google_scholar"
    label = "Google Scholar"
    min_interval = 5.0
    requires_key = False

    def available(self) -> bool:
        try:
            import scholarly  # noqa: F401
            return True
        except Exception:
            return False

    def search(self, query: str, limit: int = 25, **kwargs) -> list[Paper]:
        if not self.available():
            return []
        from scholarly import scholarly  # type: ignore
        papers: list[Paper] = []
        gen = scholarly.search_pubs(query)
        for _ in range(min(limit, 20)):
            try:
                r = next(gen)
            except StopIteration:
                break
            except Exception:
                break
            bib = r.get("bib", {})
            authors = [Author(name=n) for n in bib.get("author", [])] \
                if isinstance(bib.get("author"), list) else \
                [Author(name=a) for a in str(bib.get("author", "")).split(" and ")]
            year = None
            if str(bib.get("pub_year", "")).isdigit():
                year = int(bib["pub_year"])
            papers.append(Paper(
                title=bib.get("title", ""),
                authors=authors,
                abstract=bib.get("abstract", "") or "",
                year=year,
                venue=bib.get("venue"),
                url=r.get("pub_url"),
                citation_count=r.get("num_citations"),
                sources=[self.name],
            ))
        return papers
