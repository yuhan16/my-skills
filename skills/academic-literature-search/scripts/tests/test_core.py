"""Offline regression tests for the deterministic core (no network).

From the library root, install pytest in the shared environment, then run:
    .venv/Scripts/python.exe -m pytest skills/academic-literature-search/scripts/tests
"""
import tempfile
from pathlib import Path

from litsearch.config import Config
from litsearch.models import Paper, Author
from litsearch.ranking import rank, Weights
from litsearch.engine import _merge_dedup
from litsearch.cache import Cache
from litsearch.notes import render_note


def _p(**kw):
    base = dict(title="T", authors=[Author("Jane Doe")], abstract="a", year=2021)
    base.update(kw)
    return Paper(**base)


def test_key_handles_empty_authors():
    p = Paper(title="X Y Z", authors=[Author("")], year=2020)
    assert p.key  # must not raise


def test_dedup_across_identifier_types():
    a = _p(arxiv_id="2006.04779", sources=["arxiv"])
    b = _p(arxiv_id="2006.04779", doi="10.1/x", citation_count=10, sources=["s2"])
    merged = _merge_dedup([a, b])
    assert len(merged) == 1
    assert set(merged[0].sources) == {"arxiv", "s2"}
    assert merged[0].citation_count == 10


def test_ranking_prefers_relevant_recent_cited():
    relevant = _p(title="offline reinforcement learning", abstract="offline rl",
                  year=2023, citation_count=500, venue="NeurIPS")
    off = _p(title="cooking pasta", abstract="recipes", year=2005, citation_count=1)
    out = rank("offline reinforcement learning", [off, relevant],
               Weights(), use_embeddings=False)
    assert out[0].title == "offline reinforcement learning"
    assert out[0].scores["final"] > out[1].scores["final"]


def test_cache_roundtrip_and_local_search():
    with tempfile.TemporaryDirectory() as d:
        c = Cache(Path(d) / "c.db")
        p = _p(title="conservative q learning", arxiv_id="1.2", citation_count=3)
        c.upsert(p)
        assert c.count() == 1
        # re-upsert same work via different-only id -> still 1 row
        c.upsert(_p(title="conservative q learning", arxiv_id="1.2", doi="10.9/z"))
        assert c.count() == 1
        hits = c.search_local("conservative")
        assert hits and "conservative" in hits[0].title.lower()
        c.close()


def test_note_renders_frontmatter_and_analysis():
    p = _p(title="CQL", venue="NeurIPS", citation_count=2500,
           authors=[Author("Aviral Kumar")])
    md = render_note(p, analysis={"summary": "lower bound", "contributions": ["a", "b"]})
    assert md.startswith("---")
    assert "[[Aviral Kumar]]" in md
    assert "lower bound" in md
    assert "2500" in md


def test_config_paths():
    cfg = Config(vault_path=Path("/tmp/v"), cache_path=Path("/tmp/v/.litsearch/c.db"))
    assert cfg.notes_dir == Path("/tmp/v/papers")
    assert cfg.authors_dir == Path("/tmp/v/authors")
