"""Author intelligence (opt-in subskill).

Only runs when explicitly requested. Two modes:

- profile(name): look up a researcher via Semantic Scholar's author API —
  affiliation, h-index, citation count, representative papers.
- influential_for(topic): aggregate authorship across the top papers for a
  topic (from a fresh search or the local cache) to surface who publishes most /
  is most cited in that area — a cheap proxy for "influential researchers" and
  "major groups" without a dedicated bibliometric service.

Community-level analysis (collaboration networks, clusters, advisor/student) is
left as a graph query over the `edges` table as the repository grows; the data
model already supports it.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

import requests

from .config import Config
from .models import Paper
from .providers.base import USER_AGENT

S2_AUTHOR_SEARCH = "https://api.semanticscholar.org/graph/v1/author/search"
AUTHOR_FIELDS = ("name,affiliations,homepage,paperCount,citationCount,hIndex,"
                 "papers.title,papers.year,papers.citationCount,papers.venue")


@dataclass
class AuthorProfile:
    name: str
    author_id: Optional[str] = None
    affiliations: list[str] = field(default_factory=list)
    homepage: Optional[str] = None
    paper_count: Optional[int] = None
    citation_count: Optional[int] = None
    h_index: Optional[int] = None
    representative_papers: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name, "author_id": self.author_id,
            "affiliations": self.affiliations, "homepage": self.homepage,
            "paper_count": self.paper_count, "citation_count": self.citation_count,
            "h_index": self.h_index,
            "representative_papers": self.representative_papers,
        }


class AuthorIntel:
    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        if config.semantic_scholar_api_key:
            self.session.headers["x-api-key"] = config.semantic_scholar_api_key

    def profile(self, name: str) -> Optional[AuthorProfile]:
        try:
            resp = self.session.get(S2_AUTHOR_SEARCH, params={
                "query": name, "fields": AUTHOR_FIELDS, "limit": 1}, timeout=30)
            resp.raise_for_status()
            data = resp.json().get("data", [])
        except requests.RequestException:
            return None
        if not data:
            return None
        a = data[0]
        papers = sorted(a.get("papers", []) or [],
                        key=lambda p: p.get("citationCount") or 0, reverse=True)
        rep = [{"title": p.get("title"), "year": p.get("year"),
                "venue": p.get("venue"), "citations": p.get("citationCount")}
               for p in papers[:10]]
        return AuthorProfile(
            name=a.get("name", name),
            author_id=a.get("authorId"),
            affiliations=a.get("affiliations") or [],
            homepage=a.get("homepage"),
            paper_count=a.get("paperCount"),
            citation_count=a.get("citationCount"),
            h_index=a.get("hIndex"),
            representative_papers=rep,
        )

    def influential_for(self, papers: list[Paper], top: int = 10) -> list[dict]:
        """Rank authors by appearances + summed citations across given papers."""
        stats: dict[str, dict] = defaultdict(
            lambda: {"papers": 0, "citations": 0, "name": ""})
        for p in papers:
            cites = p.citation_count or 0
            for a in p.authors:
                key = a.author_id or a.name
                if not key:
                    continue
                stats[key]["name"] = a.name
                stats[key]["papers"] += 1
                stats[key]["citations"] += cites
        ranked = sorted(stats.values(),
                        key=lambda s: (s["papers"], s["citations"]), reverse=True)
        return ranked[:top]
