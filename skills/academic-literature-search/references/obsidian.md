# Obsidian Integration

The vault is the durable knowledge base. The backend writes structured Markdown;
Obsidian provides browsing, backlinks, and graph view for free.

## Vault layout

```
vault/                       # the "paper-search" vault (configured path)
├── .obsidian/               # Obsidian config (vault marker)
├── papers/                  # one note per paper
├── authors/                 # author profile notes (author intelligence)
├── topics/                  # topic / research-thread MOCs (maps of content)
└── .litsearch/cache.db      # SQLite cache & edges (hidden from Obsidian)
```

The path comes from `litsearch.toml` (`vault_path`) or `LITSEARCH_VAULT`.
**Only ever write to this vault** — never the user's other Obsidian vaults.

## Paper note format — `notes.py`

Two layers:
1. **Deterministic** (written from the `Paper`, no LLM): YAML frontmatter +
   `## Bibliometrics` block. Always reproducible.
2. **Qualitative** (you supply via the `--analysis` JSON): summary, methodology,
   contributions, strengths, weaknesses, relevance, personal notes. If omitted,
   the section is a clearly-marked `> [!todo]` stub so the note is still useful
   and can be filled later.

### Frontmatter fields
`title, authors[], year, venue, doi, arxiv, url, pdf, citations, sources[],
fields[], tags[], key, dedup_id, created` (+ `relevance_score` when ranked).
These make Obsidian Dataview queries possible (e.g. "all papers from 2024 with
> 100 citations tagged #reinforcement-learning").

### Body sections
`# Title` → authors (as `[[wikilinks]]`) → `## Bibliometrics` (venue, citations,
sources, DOI/arXiv links, PDF, ranking signals) → `## Abstract` → `## Summary`
→ `## Methodology` → `## Key Contributions` → `## Strengths` →
`## Weaknesses / Limitations` → `## Relevance to My Research` →
`## Related Papers` (wikilinks) → `## Personal Notes`.

A rendered example lives in `assets/example_note.md`.

### Analysis JSON shape
```json
{
  "summary": "one paragraph: problem + overview",
  "methodology": "the core approach",
  "contributions": ["bullet", "bullet"],
  "strengths": ["bullet"],
  "weaknesses": ["bullet"],
  "relevance": "why this matters for the current research intent",
  "personal_notes": "optional"
}
```
Any field may be a string or a list of strings (lists render as bullets). Pass
it inline (`--analysis '{...}'`), as a file path, or via stdin (`--analysis -`).

## Linking conventions (the graph)

- **Authors, venues, years** → `[[wikilinks]]`, so clicking an author shows
  every paper of theirs in the vault (backlinks).
- **Related papers** → `[[Exact Paper Title]]` in `## Related Papers`. Use
  `--related <ids>` to populate from cached papers; the writer resolves titles.
- **Topics** → create/maintain a MOC note in `topics/` (e.g.
  `Offline RL.md`) that links the key papers and your synthesis. This is where
  the literature *review* lives, distinct from per-paper notes.

## Editing safety

`note` does **not** overwrite an existing note unless you pass `--overwrite`.
This protects the user's hand-edited notes and personal annotations. When
refreshing metadata after a re-search, prefer updating the topic MOC over
clobbering individual notes, or overwrite only the specific note the user asked
to refresh.

## Suggested workflow for a literature review

1. Search → write per-paper notes (`papers/`) for the shortlist.
2. Create a topic MOC in `topics/` that links those notes and contains your
   cross-paper synthesis (threads, competing approaches, gaps).
3. As the user revisits the topic, append to the MOC and add newly found papers
   — the vault becomes a living survey, not a one-shot dump.
