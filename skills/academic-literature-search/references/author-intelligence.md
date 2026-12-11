# Author Intelligence (opt-in subskill)

Implemented in `scripts/litsearch/author.py`. **Only run when the user
explicitly asks about people, groups, or communities** — not as part of a normal
paper search.

## Modes

### 1. Profile a researcher
```powershell
uv run --project ./scripts litsearch author --name "Sergey Levine" --json
```
Looks the person up via Semantic Scholar's author API and returns:
affiliation(s), homepage, paper count, total citations, h-index, and up to 10
representative (most-cited) papers. Use it to answer "who is X / what are they
known for / where are they".

If a name is ambiguous (common names, multiple records), say so — the API
returns the top match, which may not be the intended person. Cross-check the
affiliation and representative papers before asserting identity.

### 2. Influential authors for a topic
```powershell
uv run --project ./scripts litsearch author --topic "offline reinforcement learning" `
    --papers 25 --influencers 10 --json
# add --topic-local to aggregate over the local cache instead of a fresh search
```
Gathers the top papers for the topic (fresh search or local cache), then ranks
authors by appearances and summed citations across those papers. This is a cheap,
transparent proxy for "who publishes the most / most-cited work here" and surfaces
likely **major groups** (co-occurring author clusters). It is *not* a true
bibliometric authority ranking — present it as "most prominent in this result
set", and widen `--papers` for a more stable picture.

## Writing author notes

Render influential authors or a profile into `authors/` as Markdown (frontmatter
with affiliation/h-index/citations, body with representative papers as
`[[wikilinks]]` to paper notes that exist in the vault). This connects authors to
their papers in the graph and accumulates a who's-who of the user's field over
time.

## Community analysis — the growth path

The data model already supports richer analysis as the repository fills (see
`schema.md`):
- **Collaboration networks** — co-authorship edges derived from the `edges`
  table (authors sharing papers) → cluster to find research groups.
- **Most influential authors in a field** — aggregate across all cached papers
  for a tag/topic rather than a single query.
- **Advisor–student / lineage** — inferable over time from recurring
  senior+junior co-authorship patterns; store as typed edges when added.

These aren't wired up yet; the schema is intentionally ready for them so the
subskill can grow without migration. Don't claim these capabilities to the user
until implemented — describe them as roadmap if asked.
