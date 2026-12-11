# Data Model & Storage Schema

## The `Paper` (canonical record) — `models.py`

Every provider normalizes into this shape, so cache, ranking, and notes never
see source-specific fields.

| Field | Type | Notes |
|---|---|---|
| `title` | str | whitespace-normalized |
| `authors` | list[Author] | `Author(name, author_id?, affiliation?)` |
| `abstract` | str | may be empty (DBLP, some Crossref) |
| `year` | int? | |
| `venue` | str? | canonical name preferred (DBLP/Crossref) |
| `doi`, `arxiv_id` | str? | normalized (lowercased DOI, version-stripped arXiv id) |
| `url`, `pdf_url` | str? | landing page / open-access PDF |
| `citation_count`, `influential_citation_count`, `reference_count` | int? | best-effort; mostly from Semantic Scholar / Crossref |
| `fields_of_study` | list[str] | subjects / arXiv categories |
| `sources` | list[str] | which providers returned this (post-merge: union) |
| `external_ids` | dict | `{"S2": ..., "DBLP": ..., "DOI": ...}` |
| `published`, `updated` | str? | ISO dates when known |
| `scores` | dict | ranking scratch space (not identity) |

### Identity & dedup
- `dedup_id` — `doi:…` if present, else `arxiv:…`, else `hash:…` (sha1 of
  normalized title + first author + year).
- `identifier_keys()` — **all** strong ids (DOI and arXiv, including those in
  `external_ids`). Two records that share *any* key are the same work. This is
  what lets an arXiv-only record and a DOI+arXiv record merge instead of
  duplicating. Used by both the engine's in-batch dedup and the cache's upsert.
- `key` — stable, filesystem-safe slug (`lastname-year-title-words`) for
  filenames and lookups. Robust to empty author names.
- `merge(other)` — prefers non-empty values, takes the max of citation counts,
  unions `sources` and `external_ids`, keeps the longer author list.

## SQLite cache — `cache.py`

Default location: `<vault>/.litsearch/cache.db`. Tables:

- **`papers`** — one row per work. Columns mirror key `Paper` fields for
  indexing (`doi`, `arxiv_id`, `year`, `citation_count`), plus full `data`
  (Paper JSON), `first_seen`/`last_seen`, and `note_path` once a note is
  written. Upsert matches existing rows across identifier types (dedup_id, doi,
  arxiv_id) and merges, keeping the original primary key stable.
- **`papers_fts`** — FTS5 full-text index over title+abstract for local search.
  Falls back to `LIKE` automatically if the SQLite build lacks FTS5.
- **`authors`** — `author_key` (provider id or normalized name) → name/data.
- **`edges`** — the knowledge-graph seed: `(src, dst, etype, weight)` with
  `etype` in `{authored_by, cites, about_topic, related}`. Today we populate
  `authored_by`; the schema is ready for citation and topic edges.
- **`queries`** — a log of past searches (query, sources, n_results, ts) for
  audit and future cache-warming heuristics.

### Local-first retrieval
`search_local(query, limit)` uses FTS5 (ranked) when available, else a `LIKE`
scan ordered by citations. The engine consults this before any network call and
can answer fully offline when the cache has enough strong matches
(`from_cache: true`).

## Knowledge graph — present and future

The `edges` table makes the repository a graph, not a pile of independent
searches. Current: `authored_by` (so `author_papers(author_key)` and
influential-author aggregation work). Designed-for-next, no schema change
needed:
- **`cites`** — populate from Semantic Scholar references to enable
  citation-graph queries (ancestors/descendants of a paper).
- **`about_topic`** — link papers to topic MOC notes in `topics/`.
- **`related`** — embedding-nearest-neighbor links for "more like this".

On disk, Obsidian `[[wikilinks]]` mirror these edges so the graph is visible in
Obsidian's graph view as well as queryable in SQLite.
