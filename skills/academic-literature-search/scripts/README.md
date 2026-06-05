# litsearch

Backend for the **academic-literature-search** skill: multi-source academic search,
caching, ranking, and Obsidian note generation.

## Setup (uv)

```bash
cd academic-literature-search/scripts
uv sync                      # light install (search + cache + lexical ranking)
uv sync --extra embeddings   # add local semantic ranking (sentence-transformers)
```

## Quick CLI

```bash
uv run litsearch search "offline reinforcement learning conservative q-learning" \
    --sources arxiv,semantic_scholar,openreview --limit 40 --rank --top 10 --json

uv run litsearch local "conservative q learning"      # search the local cache only
uv run litsearch note <paper_id>                       # write/update an Obsidian note
uv run litsearch author "Sergey Levine" --papers 10    # author intelligence (on demand)
uv run litsearch config                                # show resolved config/paths
```

Config resolution (highest priority first): CLI flags → env vars (`LITSEARCH_*`) →
`litsearch.toml` → defaults. See `litsearch/config.py`.
