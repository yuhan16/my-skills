# my-skills

A personal library of customized [Claude Code](https://claude.com/claude-code) skills.

Each skill packages a focused capability — instructions, reference docs, and (where
useful) a real code backend — that Claude can invoke automatically when a task
matches. Skills live under `skills/`, one directory per skill, each with a
`SKILL.md` describing when and how it triggers.

## Layout

```
skills/
  <skill-name>/
    SKILL.md        # what the skill does and when it triggers
    references/     # supporting docs Claude reads on demand
    scripts/        # optional code backend
    assets/         # templates and examples
    evals/          # tests for triggering / behavior
```

## Skills

### academic-literature-search
Turns a research question into ranked, analyzed, well-organized literature and
accumulates it in a local Obsidian knowledge base. It searches arXiv, Semantic
Scholar, OpenReview, DBLP, and Crossref, dedups and ranks the results, then writes
structured notes so each search makes the next one better. Use it to find related
work, run a literature review, check prior art or novelty, find seminal/SOTA papers
on a topic, or identify influential researchers — Claude drives the search and
synthesizes; a Python backend (`litsearch`) does the fetching, ranking, and caching.

## Usage

Point Claude Code at this repository (or symlink individual skill directories into
your Claude skills path). Claude reads each `SKILL.md` and invokes the matching
skill automatically based on its description; you can also reference a skill by name
to invoke it explicitly. Skills with a `scripts/` backend may need a one-time setup
(e.g. `uv sync`) — see that skill's `SKILL.md` for details.
