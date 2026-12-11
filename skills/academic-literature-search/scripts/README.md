# litsearch

Backend for the **academic-literature-search** skill: multi-source academic search,
caching, ranking, and Obsidian note generation.

## Setup (uv)

From the skill folder (the directory containing `SKILL.md`), run the commands
below with uv. It installs the dependencies declared in `scripts/pyproject.toml`.

For optional semantic ranking, see the [skill setup](../SKILL.md).

## Quick CLI

```powershell
uv run --project ./scripts litsearch search "offline reinforcement learning conservative q-learning" `
    --sources arxiv,semantic_scholar,openreview --limit 40 --rank --top 10 --json

uv run --project ./scripts litsearch local "conservative q learning"      # search the local cache only
uv run --project ./scripts litsearch note "<paper_id>"                       # write/update an Obsidian note
uv run --project ./scripts litsearch author --name "Sergey Levine" --papers 10    # author intelligence (on demand)
uv run --project ./scripts litsearch config                                # show resolved config/paths
```

Config resolution (highest priority first): CLI flags → env vars (`LITSEARCH_*`) →
`litsearch.toml` → defaults. See `litsearch/config.py`.
