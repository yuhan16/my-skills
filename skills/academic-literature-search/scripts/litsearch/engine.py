"""Search orchestration: local-first, fan-out, dedup/merge, cache, rank.

Flow for a search:
1. Look in the local cache first. If it already has enough strong matches and
   the caller didn't force a refresh, we can answer offline (saves API calls).
2. Otherwise fan out across the enabled providers concurrently, normalize to
   `Paper`, and merge duplicates across sources (arXiv + S2 + DBLP for the same
   work collapse into one richer record).
3. Upsert everything into the cache (so the repo grows with each search).
4. Rank and return the top results.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Optional

from .cache import Cache
from .config import Config
from .models import Paper
from .providers import build_providers
from .ranking import Weights, rank

log = logging.getLogger("litsearch.engine")


@dataclass
class SearchResult:
    query: str
    papers: list[Paper]
    from_cache: bool = False
    per_source_counts: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _merge_dedup(papers: list[Paper]) -> list[Paper]:
    """Collapse records that share any strong identifier (DOI or arXiv id).

    Uses a simple identifier->representative map: when a new paper shares an id
    with one we've seen, merge into that representative and union all of its ids
    so later records linked through *either* id also fold in.
    """
    rep_by_id: dict[str, Paper] = {}
    reps: list[Paper] = []
    for p in papers:
        keys = p.identifier_keys()
        match = next((rep_by_id[k] for k in keys if k in rep_by_id), None)
        if match is None:
            reps.append(p)
            for k in keys:
                rep_by_id[k] = p
        else:
            match.merge(p)
            for k in match.identifier_keys():
                rep_by_id[k] = match
    return reps


class Engine:
    def __init__(self, config: Config):
        self.config = config
        self.config.ensure_dirs()
        self.cache = Cache(config.cache_path)

    def close(self) -> None:
        self.cache.close()

    # ---- main entry -------------------------------------------------------
    def search(
        self,
        query: str,
        sources: Optional[list[str]] = None,
        limit_per_source: int = 25,
        top: int = 10,
        do_rank: bool = True,
        weights: Optional[Weights] = None,
        use_embeddings: bool = True,
        local_first: bool = True,
        min_local_hits: int = 8,
        force_refresh: bool = False,
        **provider_kwargs,
    ) -> SearchResult:
        sources = sources or self.config.enabled_sources

        # 1) local-first
        if local_first and not force_refresh:
            local = self.cache.search_local(query, limit=max(top * 3, 30))
            if len(local) >= min_local_hits:
                ranked = (rank(query, local, weights,
                               self.config.embedding_model, use_embeddings)
                          if do_rank else local)
                self.cache.log_query(query, ["local"], len(ranked))
                return SearchResult(query=query, papers=ranked[:top],
                                    from_cache=True,
                                    per_source_counts={"local": len(local)},
                                    notes=["Answered from local repository "
                                           "(use --refresh to force external search)."])

        # 2) fan out
        providers = [p for p in build_providers(sources, self.config) if p.available()]
        skipped = [n for n in sources if n not in {p.name for p in providers}]
        all_papers: list[Paper] = []
        counts: dict[str, int] = {}
        with ThreadPoolExecutor(max_workers=min(8, len(providers) or 1)) as ex:
            futures = {ex.submit(self._safe_search, p, query, limit_per_source,
                                 provider_kwargs): p for p in providers}
            for fut in as_completed(futures):
                p = futures[fut]
                res = fut.result()
                counts[p.name] = len(res)
                all_papers.extend(res)

        # 3) merge + cache
        merged = _merge_dedup(all_papers)
        stored = self.cache.upsert_many(merged)
        self.cache.log_query(query, sources, len(stored))

        # 4) rank
        ranked = (rank(query, stored, weights, self.config.embedding_model,
                       use_embeddings) if do_rank else stored)
        notes = []
        if skipped:
            notes.append(f"Skipped unavailable sources (need key/dep): "
                         f"{', '.join(skipped)}")
        return SearchResult(query=query, papers=ranked[:top], from_cache=False,
                            per_source_counts=counts, notes=notes)

    def _safe_search(self, provider, query, limit, kwargs) -> list[Paper]:
        try:
            return provider.search(query, limit=limit, **kwargs)
        except Exception as e:  # one bad provider shouldn't sink the search
            log.warning("provider %s failed: %s", provider.name, e)
            return []

    def search_local_only(self, query: str, top: int = 10,
                          use_embeddings: bool = True) -> SearchResult:
        local = self.cache.search_local(query, limit=max(top * 3, 30))
        ranked = rank(query, local, None, self.config.embedding_model,
                      use_embeddings) if local else []
        return SearchResult(query=query, papers=ranked[:top], from_cache=True,
                            per_source_counts={"local": len(local)})
