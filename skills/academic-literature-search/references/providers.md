# Search Providers

Each source is a `SearchProvider` subclass in `scripts/litsearch/providers/`.
The base class (`base.py`) handles the shared session, polite User-Agent,
throttling, and retry/backoff. Every provider normalizes its raw response into
the canonical `Paper` (see `schema.md`), so the rest of the system is
source-agnostic.

## Fully implemented (free, default-on)

| Provider | `name` | Best for | Notes |
|---|---|---|---|
| arXiv | `arxiv` | CS/ML/stat/math preprints, very recent work | Atom API; ~1 req/3s; abstracts + categories + PDF |
| Semantic Scholar | `semantic_scholar` | citation counts, influential-citation counts, references, fields of study, cross-domain | Free; **optional API key** raises rate limits (set `semantic_scholar_api_key`) |
| OpenReview | `openreview` | ICLR/NeurIPS/COLM/etc. submissions, reviews, scores | Queries API v2 then v1 for coverage across eras |
| DBLP | `dblp` | authoritative CS bibliographic metadata, canonical venue names, author PIDs | No abstracts; great for venue/year/author truth |
| Crossref | `crossref` | DOI-centric metadata across **nearly all publishers** | How we surface Nature, Science, Springer, IEEE, ACM without paid APIs |

### Query tips per source
- **arXiv** matches across all fields (`all:`). Keep queries to the core
  technical phrase; it doesn't do citation ranking, so freshness/relevance carry it.
- **Semantic Scholar** is the richest single source for bibliometrics — if you
  only enable one source for importance-ranked results, pick this.
- **OpenReview** is keyed on conference content; topic words work better than
  author names. Venue/year are parsed from the venue string when present.
- **DBLP** has no abstracts, so its papers rely on title relevance; it's most
  useful merged with a source that has abstracts (dedup unifies them).
- **Crossref** uses `query.bibliographic`. Pass `venue=` via the engine's
  provider kwargs to bias toward a publisher's container title.

## Optional (need a key or are fragile) — `optional.py`

These are registered but `available()` returns False until their prerequisite
is present, so they're invisible until configured.

| Provider | `name` | Requirement | Use |
|---|---|---|---|
| Springer Nature | `springer` | `springer_api_key` (free tier) | Direct Springer/Nature-family metadata + abstracts |
| IEEE Xplore | `ieee` | `ieee_api_key` (institutional) | Direct IEEE metadata + citation counts |
| Google Scholar | `google_scholar` | `scholarly` package installed | **No official API.** Brittle, rate-limited, CAPTCHA-prone. Off by default; use sparingly and respect ToS. |

**On Nature / Science / Springer / IEEE / ACM:** Crossref already indexes their
DOIs, titles, authors, venues, and citation counts, so you get most of their
coverage with zero keys. Enable the dedicated keyed providers only when you need
publisher-specific fields (e.g. full abstracts) or higher fidelity.

To enable a keyed source, add its key to `litsearch.toml` (or the matching
`LITSEARCH_*` env var) and add its `name` to `enabled_sources` or `--sources`.

## Adding a new provider

1. Create `providers/yoursource.py` with a `SearchProvider` subclass:
   - set `name`, `label`, `min_interval`, `requires_key`;
   - implement `search(query, limit, **kwargs) -> list[Paper]`;
   - override `available()` if it needs a key/dependency;
   - use `self._get(url, params=...)` for HTTP (gets throttling + retries free).
2. Register it in `providers/__init__.py`'s `REGISTRY`.
3. That's it — cache, dedup, ranking, and notes work unchanged because you
   emit canonical `Paper` objects.

Map as many identifiers as you can (`doi`, `arxiv_id`, `external_ids`) — that's
what lets cross-source dedup merge your records with others'.
