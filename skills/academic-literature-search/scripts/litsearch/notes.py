"""Obsidian note generation.

A note has two layers:
- Deterministic metadata (YAML frontmatter + a "Bibliometrics" block) written
  from the canonical `Paper`. This never needs an LLM and is fully reproducible.
- Qualitative analysis (summary, contributions, strengths, weaknesses, relevance)
  that Claude supplies as an `analysis` dict. If omitted, we write clearly-marked
  TODO stubs so a human/agent can fill them later — the note is still useful.

Linking: authors, venue, year, topics, and related papers are written as
`[[wikilinks]]` so Obsidian's graph view connects the repository over time. This
is the on-disk seed of the knowledge graph (mirrored in the SQLite `edges` table).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from .config import Config
from .models import Paper, now_iso


def _yaml_list(items: list[str]) -> str:
    if not items:
        return "[]"
    safe = [i.replace('"', "'") for i in items if i]
    return "[" + ", ".join(f'"{i}"' for i in safe) + "]"


def _wikilink(text: str) -> str:
    text = re.sub(r"[\[\]|#^]", "", text).strip()
    return f"[[{text}]]" if text else ""


def render_note(paper: Paper, analysis: Optional[dict] = None,
                related: Optional[list[Paper]] = None) -> str:
    analysis = analysis or {}
    related = related or []
    authors = [a.name for a in paper.authors]
    tags = ["paper"] + [re.sub(r"[^a-z0-9]+", "-", f.lower()).strip("-")
                        for f in paper.fields_of_study[:6]]

    def section(key: str, default: str) -> str:
        v = analysis.get(key)
        if not v:
            return f"> [!todo] {default}"
        if isinstance(v, list):
            return "\n".join(f"- {x}" for x in v)
        return str(v)

    fm = [
        "---",
        f'title: "{paper.title.replace(chr(34), chr(39))}"',
        f"authors: {_yaml_list(authors)}",
        f'year: {paper.year or "null"}',
        f'venue: "{paper.venue or ""}"',
        f'doi: "{paper.doi or ""}"',
        f'arxiv: "{paper.arxiv_id or ""}"',
        f'url: "{paper.url or ""}"',
        f'pdf: "{paper.pdf_url or ""}"',
        f'citations: {paper.citation_count if paper.citation_count is not None else "null"}',
        f"sources: {_yaml_list(paper.sources)}",
        f"fields: {_yaml_list(paper.fields_of_study)}",
        f"tags: {_yaml_list(tags)}",
        f"key: {paper.key}",
        f"dedup_id: {paper.dedup_id}",
        f"created: {now_iso()}",
    ]
    if paper.scores:
        fm.append(f'relevance_score: {paper.scores.get("final", "")}')
    fm.append("---")

    author_links = ", ".join(_wikilink(a) for a in authors) or "—"
    bib_rows = [
        f"- **Venue:** {_wikilink(paper.venue) if paper.venue else '—'}"
        + (f" ({_wikilink(str(paper.year))})" if paper.year else ""),
        f"- **Citations:** {paper.citation_count if paper.citation_count is not None else 'n/a'}"
        + (f" (influential: {paper.influential_citation_count})"
           if paper.influential_citation_count is not None else ""),
        f"- **Sources:** {', '.join(paper.sources) or '—'}",
    ]
    if paper.doi:
        bib_rows.append(f"- **DOI:** [{paper.doi}](https://doi.org/{paper.doi})")
    if paper.arxiv_id:
        bib_rows.append(f"- **arXiv:** [{paper.arxiv_id}](https://arxiv.org/abs/{paper.arxiv_id})")
    if paper.pdf_url:
        bib_rows.append(f"- **PDF:** [link]({paper.pdf_url})")
    if paper.scores:
        s = paper.scores
        bib_rows.append(
            f"- **Ranking signals:** relevance={s.get('relevance')} "
            f"({s.get('relevance_mode')}), importance={s.get('importance')}, "
            f"freshness={s.get('freshness')} → **{s.get('final')}**")

    related_block = "\n".join(
        f"- {_wikilink(r.title)}" + (f" — {r.venue} {r.year}" if r.venue else "")
        for r in related) or "_None linked yet._"

    body = f"""# {paper.title}

**Authors:** {author_links}

## Bibliometrics
{chr(10).join(bib_rows)}

## Abstract
{paper.abstract or '_No abstract available._'}

## Summary
{section('summary', 'Problem addressed + one-paragraph overview — to fill in.')}

## Methodology
{section('methodology', 'Core method / approach — to fill in.')}

## Key Contributions
{section('contributions', 'Bullet the main contributions — to fill in.')}

## Strengths
{section('strengths', 'What this paper does well — to fill in.')}

## Weaknesses / Limitations
{section('weaknesses', 'Gaps, assumptions, failure modes — to fill in.')}

## Relevance to My Research
{section('relevance', 'Why this matters for the current research intent — to fill in.')}

## Related Papers
{related_block}

## Personal Notes
{section('personal_notes', 'Your own notes go here.')}
"""
    return "\n".join(fm) + "\n\n" + body


class NoteWriter:
    def __init__(self, config: Config):
        self.config = config
        self.config.ensure_dirs()

    def note_filename(self, paper: Paper) -> str:
        slug = re.sub(r"[^a-zA-Z0-9\- ]", "", paper.title)[:80].strip()
        slug = re.sub(r"\s+", " ", slug) or paper.key
        return f"{slug}.md"

    def write(self, paper: Paper, analysis: Optional[dict] = None,
              related: Optional[list[Paper]] = None,
              overwrite: bool = False) -> Path:
        path = self.config.notes_dir / self.note_filename(paper)
        if path.exists() and not overwrite:
            # preserve human edits: only refresh if explicitly told to
            return path
        path.write_text(render_note(paper, analysis, related), encoding="utf-8")
        return path
