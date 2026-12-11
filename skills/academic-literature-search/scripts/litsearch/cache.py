"""SQLite cache + local knowledge store.

Two jobs:
1. Canonical, deduplicated store of every paper we've seen, so a new search can
   be answered from local data first (cuts API calls and rebuilds context fast).
2. The seed of a knowledge graph: `edges` links papers<->papers (citations /
   relatedness), authors<->papers, and topics<->papers. We populate what we can
   today; the schema is ready for richer graph features later.

Full-text search uses SQLite FTS5 when available, falling back to LIKE so the
cache works on any SQLite build.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

from .models import Paper, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    dedup_id   TEXT PRIMARY KEY,
    key        TEXT,
    title      TEXT,
    abstract   TEXT,
    year       INTEGER,
    venue      TEXT,
    doi        TEXT,
    arxiv_id   TEXT,
    citation_count INTEGER,
    data       TEXT NOT NULL,          -- full Paper JSON
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    note_path  TEXT                     -- Obsidian note, once written
);
CREATE INDEX IF NOT EXISTS idx_papers_year ON papers(year);
CREATE INDEX IF NOT EXISTS idx_papers_doi ON papers(doi);
CREATE INDEX IF NOT EXISTS idx_papers_arxiv ON papers(arxiv_id);

CREATE TABLE IF NOT EXISTS authors (
    author_key TEXT PRIMARY KEY,        -- normalized name or provider id
    name       TEXT,
    data       TEXT,
    last_seen  TEXT
);

CREATE TABLE IF NOT EXISTS edges (
    src   TEXT NOT NULL,                -- e.g. paper dedup_id / author_key / topic
    dst   TEXT NOT NULL,
    etype TEXT NOT NULL,                -- 'cites' | 'authored_by' | 'about_topic' | 'related'
    weight REAL DEFAULT 1.0,
    PRIMARY KEY (src, dst, etype)
);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst, etype);

CREATE TABLE IF NOT EXISTS queries (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    query   TEXT NOT NULL,
    sources TEXT,
    n_results INTEGER,
    ts      TEXT NOT NULL
);
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
    dedup_id UNINDEXED, title, abstract, content=''
);
"""


class Cache:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.has_fts = self._init_db()

    def _init_db(self) -> bool:
        self.conn.executescript(SCHEMA)
        try:
            self.conn.executescript(FTS_SCHEMA)
            self.conn.commit()
            return True
        except sqlite3.OperationalError:
            self.conn.commit()
            return False

    # ---- writes -----------------------------------------------------------
    def _find_existing(self, paper: Paper) -> Optional[tuple[str, Paper]]:
        """Locate an existing row that refers to the same work, matching across
        identifier types (dedup_id, doi, arxiv_id). Returns (row_dedup_id, paper)."""
        candidates = [("dedup_id", paper.dedup_id)]
        if paper.doi:
            candidates.append(("doi", paper.doi))
        if paper.arxiv_id:
            candidates.append(("arxiv_id", paper.arxiv_id))
        for col, val in candidates:
            row = self.conn.execute(
                f"SELECT dedup_id, data FROM papers WHERE {col}=?", (val,)).fetchone()
            if row:
                return row["dedup_id"], Paper.from_dict(json.loads(row["data"]))
        return None

    def upsert(self, paper: Paper) -> Paper:
        """Insert or merge a paper, matching existing rows across identifier types."""
        found = self._find_existing(paper)
        if found:
            row_id, existing = found
            existing.merge(paper)
            stored = existing
            stored_pk = row_id  # keep the original primary key stable
            first_seen = None
        else:
            stored = paper
            stored_pk = paper.dedup_id
            first_seen = now_iso()
        data = json.dumps(stored.to_dict(), ensure_ascii=False)
        ts = now_iso()
        if first_seen:
            self.conn.execute(
                """INSERT INTO papers
                   (dedup_id,key,title,abstract,year,venue,doi,arxiv_id,
                    citation_count,data,first_seen,last_seen)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (stored_pk, stored.key, stored.title, stored.abstract,
                 stored.year, stored.venue, stored.doi, stored.arxiv_id,
                 stored.citation_count, data, first_seen, ts))
        else:
            self.conn.execute(
                """UPDATE papers SET key=?,title=?,abstract=?,year=?,venue=?,
                   doi=?,arxiv_id=?,citation_count=?,data=?,last_seen=?
                   WHERE dedup_id=?""",
                (stored.key, stored.title, stored.abstract, stored.year,
                 stored.venue, stored.doi, stored.arxiv_id, stored.citation_count,
                 data, ts, stored_pk))
        if self.has_fts:
            self.conn.execute("DELETE FROM papers_fts WHERE dedup_id=?",
                              (stored_pk,))
            self.conn.execute(
                "INSERT INTO papers_fts (dedup_id,title,abstract) VALUES (?,?,?)",
                (stored_pk, stored.title, stored.abstract))
        # author edges
        for a in stored.authors:
            akey = (a.author_id or a.name).strip()
            if not akey:
                continue
            self.conn.execute(
                "INSERT OR IGNORE INTO authors (author_key,name,last_seen) VALUES (?,?,?)",
                (akey, a.name, ts))
            self.conn.execute(
                "INSERT OR IGNORE INTO edges (src,dst,etype) VALUES (?,?,?)",
                (stored_pk, akey, "authored_by"))
        self.conn.commit()
        return stored

    def upsert_many(self, papers: list[Paper]) -> list[Paper]:
        return [self.upsert(p) for p in papers]

    def set_note_path(self, paper: Paper, note_path: str) -> None:
        """Record the note path on whichever existing row matches this paper
        (matched across identifier types so a post-merge dedup_id shift is fine)."""
        found = self._find_existing(paper)
        pk = found[0] if found else paper.dedup_id
        self.conn.execute("UPDATE papers SET note_path=? WHERE dedup_id=?",
                          (note_path, pk))
        self.conn.commit()

    def log_query(self, query: str, sources: list[str], n: int) -> None:
        self.conn.execute(
            "INSERT INTO queries (query,sources,n_results,ts) VALUES (?,?,?,?)",
            (query, ",".join(sources), n, now_iso()))
        self.conn.commit()

    def add_edge(self, src: str, dst: str, etype: str, weight: float = 1.0) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO edges (src,dst,etype,weight) VALUES (?,?,?,?)",
            (src, dst, etype, weight))
        self.conn.commit()

    # ---- reads ------------------------------------------------------------
    def get(self, dedup_id: str) -> Optional[Paper]:
        row = self.conn.execute("SELECT data,note_path FROM papers WHERE dedup_id=?",
                                (dedup_id,)).fetchone()
        if not row:
            return None
        p = Paper.from_dict(json.loads(row["data"]))
        return p

    def get_by_any_id(self, ident: str) -> Optional[Paper]:
        """Look up by dedup_id, doi, arxiv_id, or key."""
        ident = ident.strip()
        for col, val in (("dedup_id", ident), ("doi", ident.lower()),
                         ("arxiv_id", ident), ("key", ident)):
            row = self.conn.execute(
                f"SELECT data FROM papers WHERE {col}=?", (val,)).fetchone()
            if row:
                return Paper.from_dict(json.loads(row["data"]))
        return None

    def note_path(self, dedup_id: str) -> Optional[str]:
        row = self.conn.execute("SELECT note_path FROM papers WHERE dedup_id=?",
                                (dedup_id,)).fetchone()
        return row["note_path"] if row else None

    def search_local(self, query: str, limit: int = 25) -> list[Paper]:
        """Local-first retrieval. FTS5 when available, else LIKE."""
        rows = []
        if self.has_fts:
            try:
                fts_query = " OR ".join(t for t in query.split() if t.isalnum())
                rows = self.conn.execute(
                    """SELECT p.data FROM papers_fts f JOIN papers p
                       ON p.dedup_id=f.dedup_id
                       WHERE papers_fts MATCH ?
                       ORDER BY rank LIMIT ?""",
                    (fts_query or query, limit)).fetchall()
            except sqlite3.OperationalError:
                rows = []
        if not rows:
            like = f"%{query}%"
            rows = self.conn.execute(
                """SELECT data FROM papers
                   WHERE title LIKE ? OR abstract LIKE ?
                   ORDER BY citation_count DESC NULLS LAST LIMIT ?""",
                (like, like, limit)).fetchall()
        return [Paper.from_dict(json.loads(r["data"])) for r in rows]

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) c FROM papers").fetchone()["c"]

    def author_papers(self, author_key: str) -> list[Paper]:
        rows = self.conn.execute(
            """SELECT p.data FROM edges e JOIN papers p ON p.dedup_id=e.src
               WHERE e.dst=? AND e.etype='authored_by'""", (author_key,)).fetchall()
        return [Paper.from_dict(json.loads(r["data"])) for r in rows]

    def close(self) -> None:
        self.conn.close()
