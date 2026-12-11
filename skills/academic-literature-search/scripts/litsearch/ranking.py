"""Configurable multi-signal ranking.

final = w_relevance * relevance      # semantic (embeddings) or lexical fallback
      + w_importance * importance    # log-scaled citation count
      + w_freshness  * freshness     # recency decay
      + w_venue      * venue_prior    # light prior for top venues

Relevance prefers local sentence-transformer embeddings (cosine sim of the
query against title+abstract). If the `embeddings` extra isn't installed, we
fall back to a lexical Jaccard/overlap score so ranking still works on a bare
install — it just degrades gracefully rather than erroring.

All weights are configurable so the user can dial toward freshness (survey of
the latest work) or importance (find the seminal papers).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from .models import Paper

_WORD = re.compile(r"[a-z0-9]+")

# A small venue prior. Not exhaustive — a gentle nudge, not a gate.
TOP_VENUES = {
    "neurips", "nips", "icml", "iclr", "aaai", "ijcai", "acl", "emnlp",
    "naacl", "cvpr", "iccv", "eccv", "kdd", "sigir", "www", "colm",
    "nature", "science", "pnas", "jmlr", "tpami", "corl", "aistats", "uai",
}


@dataclass
class Weights:
    relevance: float = 0.55
    importance: float = 0.20
    freshness: float = 0.15
    venue: float = 0.10

    @classmethod
    def preset(cls, name: str) -> "Weights":
        presets = {
            "balanced": cls(),
            "relevance": cls(0.75, 0.10, 0.10, 0.05),
            "importance": cls(0.35, 0.45, 0.05, 0.15),
            "fresh": cls(0.45, 0.10, 0.40, 0.05),
        }
        return presets.get(name, cls())


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _lexical_relevance(query: str, paper: Paper) -> float:
    q = _tokens(query)
    if not q:
        return 0.0
    d = _tokens(paper.search_text())
    if not d:
        return 0.0
    overlap = len(q & d)
    return overlap / len(q)  # fraction of query terms present


def _importance(paper: Paper) -> float:
    c = paper.citation_count or 0
    return math.log1p(c) / math.log1p(10000)  # ~1.0 at 10k citations


def _freshness(paper: Paper, half_life_years: float = 4.0) -> float:
    year = paper.year
    if not year:
        return 0.3  # unknown date: neutral-ish
    age = max(0, datetime.now().year - year)
    return 0.5 ** (age / half_life_years)


def _venue_prior(paper: Paper) -> float:
    v = (paper.venue or "").lower()
    return 1.0 if any(tv in v for tv in TOP_VENUES) else 0.0


class EmbeddingScorer:
    """Lazy-loaded sentence-transformer. None if the extra isn't installed."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self._ok: Optional[bool] = None

    def available(self) -> bool:
        if self._ok is not None:
            return self._ok
        try:
            from sentence_transformers import SentenceTransformer  # noqa
            self._ok = True
        except Exception:
            self._ok = False
        return self._ok

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def relevance(self, query: str, papers: list[Paper]) -> list[float]:
        import numpy as np
        model = self._load()
        texts = [p.search_text() or p.title for p in papers]
        q_emb = model.encode([query], normalize_embeddings=True)
        d_emb = model.encode(texts, normalize_embeddings=True,
                             batch_size=32, show_progress_bar=False)
        sims = (np.asarray(d_emb) @ np.asarray(q_emb).T).ravel()
        # map cosine [-1,1] -> [0,1]
        return [float((s + 1) / 2) for s in sims]


def rank(query: str, papers: list[Paper], weights: Weights | None = None,
         model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
         use_embeddings: bool = True) -> list[Paper]:
    """Score and sort papers in-place-ish; returns a new sorted list.

    Each paper's `scores` dict is populated so the caller (and notes/UI) can
    show *why* something ranked where it did.
    """
    weights = weights or Weights()
    if not papers:
        return []

    # relevance
    rel: list[float]
    scorer = EmbeddingScorer(model_name)
    mode = "lexical"
    if use_embeddings and scorer.available():
        try:
            rel = scorer.relevance(query, papers)
            mode = "semantic"
        except Exception:
            rel = [_lexical_relevance(query, p) for p in papers]
    else:
        rel = [_lexical_relevance(query, p) for p in papers]

    for p, r in zip(papers, rel):
        imp = _importance(p)
        fresh = _freshness(p)
        venue = _venue_prior(p)
        final = (weights.relevance * r + weights.importance * imp
                 + weights.freshness * fresh + weights.venue * venue)
        p.scores = {
            "relevance": round(r, 4),
            "relevance_mode": mode,  # type: ignore[dict-item]
            "importance": round(imp, 4),
            "freshness": round(fresh, 4),
            "venue_prior": round(venue, 4),
            "final": round(final, 4),
        }
    return sorted(papers, key=lambda p: p.scores.get("final", 0.0), reverse=True)
