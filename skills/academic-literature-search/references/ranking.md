# Ranking

Implemented in `scripts/litsearch/ranking.py`. The score is a weighted blend of
four signals, each normalized to roughly [0, 1]:

```
final = w_relevance * relevance     # how well it matches the query
      + w_importance * importance   # log-scaled citation count
      + w_freshness  * freshness    # recency decay
      + w_venue      * venue_prior  # light prior for top venues
```

Every ranked paper carries a `scores` dict (`relevance`, `relevance_mode`,
`importance`, `freshness`, `venue_prior`, `final`) so the ranking is explainable
— surface the reasoning to the user instead of treating `final` as a black box.

## The signals

- **relevance** — cosine similarity between the query and each paper's
  `title + abstract`, using local sentence-transformer embeddings
  (`relevance_mode: "semantic"`). If the `embeddings` extra isn't installed, it
  falls back to lexical query-term overlap (`relevance_mode: "lexical"`) so
  ranking still works — just less semantically. Install with
  the `--extra embeddings` option described in `SKILL.md` for the better behavior.
- **importance** — `log1p(citations) / log1p(10000)`, so ~1.0 around 10k
  citations and diminishing returns above. Papers with no citation data (e.g.
  DBLP-only) score 0 here; they can still rank via relevance/freshness.
- **freshness** — exponential decay with a 4-year half-life. Unknown year → 0.3
  (neutral-ish). New papers legitimately have low importance but high freshness.
- **venue_prior** — 1.0 if the venue matches a small top-venue list
  (NeurIPS, ICML, ICLR, ACL, CVPR, Nature, Science, JMLR, …), else 0. A gentle
  nudge, not a gate; weighted lightly on purpose.

## Presets (`--profile`)

| Preset | relevance | importance | freshness | venue | When |
|---|---|---|---|---|---|
| `balanced` (default) | 0.55 | 0.20 | 0.15 | 0.10 | general lit review |
| `relevance` | 0.75 | 0.10 | 0.10 | 0.05 | tightly on-topic only |
| `importance` | 0.35 | 0.45 | 0.05 | 0.15 | find seminal / foundational work |
| `fresh` | 0.45 | 0.10 | 0.40 | 0.05 | "what's the latest on…" |

Map the user's Stage-2 intent to a preset: "foundational papers" → `importance`,
"recent advances" → `fresh`, "exactly my niche" → `relevance`.

## Tuning

`Weights` is a dataclass; presets are in `Weights.preset(name)`. To add a custom
profile, extend that dict. Because weights are explicit and scores are exposed,
you can explain any ranking decision and adjust if the user disagrees ("these
are too old" → switch to `fresh` and re-rank — no new fetch needed if the papers
are cached).

## Caveats to communicate

- Citation counts lag for recent papers — `importance` under-rates 2024–2025
  work. Lean on `fresh`/`relevance` for the cutting edge.
- Lexical fallback can miss paraphrases (e.g. "batch RL" vs "offline RL").
  Prefer semantic mode for conceptual queries; include synonyms in the query
  regardless.
- The venue list is intentionally short; absence of a venue prior ≠ low quality.
