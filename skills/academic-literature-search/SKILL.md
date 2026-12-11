---
name: academic-literature-search
description: >-
  Discover, rank, analyze, and organize academic papers into a local Obsidian
  knowledge base. Use WHENEVER the user wants to find related work, do a
  literature review or survey, write a related-work / background section, check
  prior art or novelty for a research idea, find the seminal or state-of-the-art
  papers on a topic, identify influential researchers or groups, or save/organize
  papers into notes — especially in AI, ML, reinforcement learning, multi-agent
  systems, computer science, mathematics, and engineering. Trigger even without
  the word "search": "what's been done on…", "is this idea novel", "find papers
  about…", "who works on…", "summarize the literature on…", "I'm writing a paper
  on X and need references", or pasting an abstract/draft asking for related work
  all qualify. It searches arXiv, Semantic Scholar, OpenReview, DBLP, and
  Crossref, dedups and ranks results, writes structured Obsidian notes, and
  caches everything locally so the knowledge base grows over time.
---

# Academic Literature Search & Knowledge Management

This skill turns a research question into ranked, analyzed, well-organized
literature — and accumulates that knowledge in a local Obsidian vault so each
search makes the next one better. You do the thinking (intent
extraction, refinement, analysis); a Python backend (`litsearch`) does the
deterministic work (multi-source fetching, dedup, ranking, caching, note files).

## Mental model

The backend is a tool, not the brain. It hands you normalized, ranked papers as
JSON. Your job is to understand the user's real research intent, drive the
search well, then read and synthesize — explaining how papers relate, what the
trends are, and where the gaps are. A list of titles is not a literature review;
the synthesis is the value you add.

## Run this skill

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run
these examples from the directory containing this `SKILL.md`. uv prepares the
Python environment using [the backend's dependency list](scripts/pyproject.toml).

```powershell
uv run --project ./scripts litsearch --help
uv run --project ./scripts litsearch config
```

The base install supports search, lexical ranking, and notes. To use local
semantic ranking, add `--extra embeddings` before `litsearch` in the commands
below (for example, `uv run --project ./scripts --extra embeddings litsearch search "offline RL"`).

`config` shows the vault and cache locations. In a Git checkout the default
vault is `vault/` at the repository root. For a standalone copy outside Git it
is `vault/` in the skill folder. To keep notes elsewhere, set `LITSEARCH_VAULT`
to the chosen absolute path, or set `vault_path` in `litsearch.toml` in the skill
folder. Check this location before searching or writing notes.

## The workflow

Follow these stages in order. Stages 1–2 are conversational; stage 3 onward
drives the backend. Don't skip the refinement step — a 30-second confirmation
prevents an expensive, off-target search.

### Stage 1 — Extract research intent

The user gives at minimum a paragraph describing a problem, idea, or direction.
They may also attach a draft, proposal, report, or notes. Read everything, then
produce a compact structured summary:

- **Research topic** — one or two sentences in your own words.
- **Key concepts / keywords** — the terms you'd actually search on, including
  synonyms and the community's preferred phrasing (e.g. "offline RL" ≈ "batch
  reinforcement learning"). Good keywords are the single biggest lever on
  search quality.
- **Methodologies / problem formulations** — what kind of approach or setting.
- **Adjacent fields** — neighboring areas where relevant work hides.
- **Likely venues** — where this work gets published (helps you sanity-check
  results and spot missing sources).

Keep it tight. You're orienting, not writing an essay.

### Stage 2 — Refine interactively (confirm before searching)

Show the user your extracted understanding and **ask before you search**:

- Confirm the topic framing is right.
- Propose additional or alternative keywords and ask which to include.
- Surface ambiguities (which sub-problem? which application domain? how recent?).
- Ask about scope: breadth vs. depth, recency vs. seminal work, how many papers.

Only proceed once the user confirms. If they say "just go", use your best
judgment — but still state the keywords you're about to use so they can veto.

This refinement maps directly onto ranking presets (see Stage 4): "I want the
latest work" → `fresh`; "find the foundational papers" → `importance`; default
→ `balanced`.

### Stage 3 — Multi-source search

The backend searches the local cache first, then fans out across providers,
dedups across sources (the same paper from arXiv + Semantic Scholar + DBLP
collapses into one richer record), caches everything, and ranks.

```powershell
uv run --project ./scripts litsearch search "<your refined query>" `
    --sources arxiv,semantic_scholar,openreview,dblp,crossref `
    --limit 30 --top 12 --json
```

- Run one focused query per distinct sub-topic rather than one giant query;
  union the results in your head. Two or three angles beat one kitchen-sink
  string.
- `--top` controls how many ranked papers come back. Ask for ~10–15 and read
  them; widen if coverage feels thin.
- Add `--profile fresh|importance|relevance|balanced` to steer ranking.
- If the local cache already answers well, the result is marked
  `from_cache: true`. To force fresh external results, add `--refresh`.
- Sources you didn't enable (or that need a key, like IEEE/Springer) are listed
  under `notes` as skipped — mention this to the user if coverage matters.

Network etiquette and resilience: providers are throttled and retry on
429/5xx. If one source times out it's skipped, not fatal — the search still
returns what the others found. Don't hammer with many rapid calls.

See `references/providers.md` for what each source is good at and how to add new
ones.

### Stage 4 — Rank and select

Ranking blends four configurable signals: **relevance** (semantic similarity via
local embeddings, or a lexical fallback), **importance** (citation count),
**freshness** (recency), and a light **venue** prior. Every returned paper
carries a `scores` object so you can see *why* it ranked where it did — use it,
and don't trust a single number blindly. A 2024 paper with few citations isn't
unimportant; it's new. Read the scores in context.

Present the top ~10 as a ranked shortlist plus a few "also relevant" papers.
For each, give the user enough to triage: title, authors, venue/year, citation
count, and a one-line why-it's-here. Then ask which they want full notes for, or
offer to write notes for the whole shortlist.

See `references/ranking.md` for the scoring model and how to tune weights.

### Stage 5 — Analyze, summarize, and save

This is where you add the most value. For the selected papers:

1. **Read** the abstract (in the JSON) and, when it matters, fetch the paper
   (arXiv/PDF URL is in the record) to go deeper than the abstract.
2. **Write the analysis** for each paper as a small JSON object and hand it to
   the note writer, which renders a structured Obsidian note (metadata is filled
   automatically; you supply the judgment):

   ```powershell
   uv run --project ./scripts litsearch note "<paper_id>" --overwrite --json `
       --analysis '{"summary": "...", "methodology": "...",
                    "contributions": ["...", "..."], "strengths": ["..."],
                    "weaknesses": ["..."], "relevance": "why it matters here"}'
   ```

   `<paper_id>` is the `dedup_id`, `doi`, `arxiv_id`, or `key` from the search
   JSON. Pass `--related id1,id2` to wikilink related papers. Omit `--overwrite`
   to avoid clobbering notes the user has hand-edited. You can also pipe the
   analysis JSON via `--analysis -`.

3. **Synthesize across papers** in your reply to the user — this is the
   literature-review payload, not just per-paper notes:
   - how the papers relate (lineages, who-builds-on-whom);
   - major research threads and competing approaches;
   - what's converged vs. still contested;
   - **gaps** — what's missing, under-explored, or where the user's idea could
     contribute. If the user was checking novelty, answer that directly.

Notes land in the vault's `papers/` folder with YAML frontmatter, bibliometrics,
your analysis, and `[[wikilinks]]` to authors, venues, and related papers, so
the Obsidian graph connects the repository over time. See
`references/obsidian.md` for the note format and vault layout.

## Local-first knowledge base

Every search writes its results into the cache, so the repository grows. Before
any external call the backend checks the cache; a repeat or nearby query can be
answered offline (`from_cache: true`), saving time and API budget. To search
only what you already have:

```powershell
uv run --project ./scripts litsearch local "<query>" --top 10 --json
uv run --project ./scripts litsearch stats   # how many papers are in the repo
```

When a user returns to a topic they've explored before, prefer `local` first and
only `--refresh` for genuinely new ground. The SQLite store also records
author↔paper edges — the seed of a knowledge graph (see `references/schema.md`).

## Author intelligence (only when asked)

Do **not** run this unless the user explicitly asks about people/groups/communities.

```powershell
# profile a specific researcher
uv run --project ./scripts litsearch author --name "Sergey Levine" --json
# rank influential authors for a topic (aggregates over the top papers)
uv run --project ./scripts litsearch author --topic "offline reinforcement learning" `
    --papers 25 --influencers 10 --json
```

See `references/author-intelligence.md` for profiles, influential-author
ranking, and where community/collaboration analysis is heading.

## Reference files

Read these when you need the detail; don't preload them:

- `references/providers.md` — each source's strengths, query tips, adding a new provider, optional keyed sources (IEEE/Springer/Nature/Science via Crossref + keys), Google Scholar caveats.
- `references/ranking.md` — the scoring model, presets, and tuning weights.
- `references/obsidian.md` — note template, frontmatter fields, vault layout, linking conventions.
- `references/schema.md` — `Paper` model, SQLite tables, dedup/identity, knowledge-graph edges.
- `references/author-intelligence.md` — the author subskill in depth.

## Operating principles

- **Confirm intent before spending a search.** Keywords are the lever; get them
  right with the user first.
- **One query per angle.** Focused queries rank better than one long string.
- **Synthesis > lists.** The relationships and gaps are the deliverable.
- **Grow the base.** Reuse the cache; only fetch new ground.
- **Degrade gracefully.** A dead source is skipped, not fatal — report coverage
  honestly rather than pretending.
- **Respect the vault.** Write only to the configured `paper-search` vault, and
  don't overwrite hand-edited notes unless asked.
