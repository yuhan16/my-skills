# litsearch

Backend for the **academic-literature-search** skill: multi-source academic search,
caching, ranking, and Obsidian note generation.

## Setup (uv)

From the library root, install into the shared environment:

```powershell
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
```

For optional semantic ranking, see the [skill setup](../SKILL.md).

## Quick CLI

```powershell
.\.venv\Scripts\litsearch.exe search "offline reinforcement learning conservative q-learning" `
    --sources arxiv,semantic_scholar,openreview --limit 40 --rank --top 10 --json

.\.venv\Scripts\litsearch.exe local "conservative q learning"      # search the local cache only
.\.venv\Scripts\litsearch.exe note "<paper_id>"                       # write/update an Obsidian note
.\.venv\Scripts\litsearch.exe author --name "Sergey Levine" --papers 10    # author intelligence (on demand)
.\.venv\Scripts\litsearch.exe config                                # show resolved config/paths
```

Config resolution (highest priority first): CLI flags → env vars (`LITSEARCH_*`) →
`litsearch.toml` → defaults. See `litsearch/config.py`.
