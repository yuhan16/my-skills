"""Command-line interface for litsearch.

Designed to be driven by the skill (Claude) but also pleasant for a human.
Every command supports `--json` for machine-readable output; without it you get
a compact human summary.

Commands:
  search   fan out across providers, dedup, rank, cache, (optionally) write notes
  local    search the local cache only (no network)
  note     write/update an Obsidian note for a cached paper (with analysis JSON)
  author   author intelligence: profile a person OR rank influencers for a topic
  config   print resolved configuration & paths
  stats    repository statistics
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .author import AuthorIntel
from .config import load_config
from .engine import Engine
from .models import Paper, papers_to_json
from .notes import NoteWriter
from .ranking import Weights


def _print_json(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def _read_analysis_arg(arg: str) -> str:
    """Resolve --analysis into JSON text.

    Order: '-' = stdin; a string that looks like JSON ('{'/'[') is used as-is;
    otherwise treat as a file path. We must NOT stat() arbitrary long strings —
    a JSON blob exceeds the filesystem's 255-byte name limit and Path.exists()
    raises ENAMETOOLONG, so we sniff JSON first.
    """
    if arg == "-":
        return sys.stdin.read()
    stripped = arg.lstrip()
    if stripped[:1] in ("{", "["):
        return arg
    try:
        p = Path(arg)
        if p.is_file():
            return p.read_text(encoding="utf-8")
    except OSError:
        pass
    return arg  # fall back to treating it as literal JSON text


def _paper_brief(p: Paper) -> dict:
    return {
        "key": p.key,
        "dedup_id": p.dedup_id,
        "title": p.title,
        "authors": [a.name for a in p.authors][:6],
        "year": p.year,
        "venue": p.venue,
        "citations": p.citation_count,
        "doi": p.doi,
        "arxiv_id": p.arxiv_id,
        "url": p.url,
        "sources": p.sources,
        "scores": p.scores,
        "abstract": p.abstract,
    }


def _human_results(res) -> None:
    print(f"\nQuery: {res.query}")
    src = ", ".join(f"{k}={v}" for k, v in res.per_source_counts.items())
    print(f"Sources: {src}  |  from_cache={res.from_cache}")
    for n in res.notes:
        print(f"  · {n}")
    print("-" * 72)
    for i, p in enumerate(res.papers, 1):
        cite = f"{p.citation_count}c" if p.citation_count is not None else "—"
        score = p.scores.get("final", "")
        print(f"{i:2}. [{score}] {p.title}")
        print(f"     {', '.join(a.name for a in p.authors[:4])}"
              f"{' et al.' if len(p.authors) > 4 else ''}"
              f"  | {p.venue or '?'} {p.year or ''} | {cite} | {', '.join(p.sources)}")


def cmd_search(args) -> int:
    cfg = load_config(vault=args.vault, cache=args.cache)
    eng = Engine(cfg)
    sources = args.sources.split(",") if args.sources else None
    weights = Weights.preset(args.profile) if args.profile else None
    res = eng.search(
        args.query,
        sources=sources,
        limit_per_source=args.limit,
        top=args.top,
        do_rank=args.rank,
        weights=weights,
        use_embeddings=not args.no_embeddings,
        local_first=not args.refresh,
        force_refresh=args.refresh,
    )
    if args.write_notes:
        nw = NoteWriter(cfg)
        for p in res.papers:
            path = nw.write(p)
            eng.cache.set_note_path(p, str(path))
    eng.close()
    if args.json:
        _print_json({
            "query": res.query,
            "from_cache": res.from_cache,
            "per_source_counts": res.per_source_counts,
            "notes": res.notes,
            "papers": [_paper_brief(p) for p in res.papers],
        })
    else:
        _human_results(res)
    return 0


def cmd_local(args) -> int:
    cfg = load_config(vault=args.vault, cache=args.cache)
    eng = Engine(cfg)
    res = eng.search_local_only(args.query, top=args.top,
                                use_embeddings=not args.no_embeddings)
    eng.close()
    if args.json:
        _print_json({"query": res.query,
                     "papers": [_paper_brief(p) for p in res.papers]})
    else:
        _human_results(res)
    return 0


def cmd_note(args) -> int:
    cfg = load_config(vault=args.vault, cache=args.cache)
    eng = Engine(cfg)
    paper = eng.cache.get_by_any_id(args.paper_id)
    if paper is None:
        print(f"Paper not found in cache: {args.paper_id}", file=sys.stderr)
        eng.close()
        return 1
    analysis = None
    if args.analysis:
        text = _read_analysis_arg(args.analysis)
        analysis = json.loads(text)
    related = []
    if args.related:
        for rid in args.related.split(","):
            rp = eng.cache.get_by_any_id(rid.strip())
            if rp:
                related.append(rp)
    nw = NoteWriter(cfg)
    path = nw.write(paper, analysis=analysis, related=related,
                    overwrite=args.overwrite)
    eng.cache.set_note_path(paper, str(path))
    eng.close()
    if args.json:
        _print_json({"note_path": str(path), "key": paper.key})
    else:
        print(f"Wrote note: {path}")
    return 0


def cmd_author(args) -> int:
    cfg = load_config(vault=args.vault, cache=args.cache)
    intel = AuthorIntel(cfg)
    if args.name:
        prof = intel.profile(args.name)
        if prof is None:
            print(f"No profile found for: {args.name}", file=sys.stderr)
            return 1
        if args.json:
            _print_json(prof.to_dict())
        else:
            print(f"{prof.name}  |  h-index={prof.h_index}  "
                  f"citations={prof.citation_count}  papers={prof.paper_count}")
            print("Affiliations:", ", ".join(prof.affiliations) or "—")
            for p in prof.representative_papers:
                print(f"  - ({p['year']}) {p['title']} [{p['citations']}c]")
        return 0
    # topic mode: gather papers then rank authors
    eng = Engine(cfg)
    if args.topic_local:
        res = eng.search_local_only(args.topic, top=args.papers)
    else:
        res = eng.search(args.topic, top=args.papers, do_rank=True,
                         use_embeddings=not args.no_embeddings)
    ranked = intel.influential_for(res.papers, top=args.influencers)
    eng.close()
    if args.json:
        _print_json({"topic": args.topic, "influential_authors": ranked})
    else:
        print(f"Influential authors for: {args.topic}")
        for a in ranked:
            print(f"  - {a['name']}: {a['papers']} papers, {a['citations']} citations")
    return 0


def cmd_config(args) -> int:
    cfg = load_config(vault=args.vault, cache=args.cache)
    cfg.ensure_dirs()
    _print_json({
        "vault_path": str(cfg.vault_path),
        "notes_dir": str(cfg.notes_dir),
        "cache_path": str(cfg.cache_path),
        "enabled_sources": cfg.enabled_sources,
        "embedding_model": cfg.embedding_model,
        "has_s2_key": bool(cfg.semantic_scholar_api_key),
        "has_springer_key": bool(cfg.springer_api_key),
        "has_ieee_key": bool(cfg.ieee_api_key),
        "contact_email": cfg.contact_email,
    })
    return 0


def cmd_stats(args) -> int:
    cfg = load_config(vault=args.vault, cache=args.cache)
    eng = Engine(cfg)
    n = eng.cache.count()
    eng.close()
    _print_json({"papers_in_cache": n, "cache_path": str(cfg.cache_path)})
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="litsearch",
                                description="Academic literature search & KB")
    p.add_argument("--vault", help="override vault path")
    p.add_argument("--cache", help="override cache db path")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="multi-source search + rank + cache")
    s.add_argument("query")
    s.add_argument("--sources", help="comma list, e.g. arxiv,semantic_scholar")
    s.add_argument("--limit", type=int, default=25, help="per-source result cap")
    s.add_argument("--top", type=int, default=10, help="final results to return")
    s.add_argument("--rank", action="store_true", default=True)
    s.add_argument("--no-rank", dest="rank", action="store_false")
    s.add_argument("--profile", choices=["balanced", "relevance", "importance", "fresh"])
    s.add_argument("--no-embeddings", action="store_true",
                   help="force lexical relevance even if model installed")
    s.add_argument("--refresh", action="store_true",
                   help="bypass local-first; force external search")
    s.add_argument("--write-notes", action="store_true",
                   help="write metadata-only Obsidian notes for results")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_search)

    l = sub.add_parser("local", help="search local cache only")
    l.add_argument("query")
    l.add_argument("--top", type=int, default=10)
    l.add_argument("--no-embeddings", action="store_true")
    l.add_argument("--json", action="store_true")
    l.set_defaults(func=cmd_local)

    n = sub.add_parser("note", help="write/update an Obsidian note")
    n.add_argument("paper_id", help="dedup_id, doi, arxiv id, or key")
    n.add_argument("--analysis", help="analysis JSON (string, file path, or '-')")
    n.add_argument("--related", help="comma list of related paper ids")
    n.add_argument("--overwrite", action="store_true",
                   help="overwrite an existing note (default preserves edits)")
    n.add_argument("--json", action="store_true")
    n.set_defaults(func=cmd_note)

    a = sub.add_parser("author", help="author intelligence (on demand)")
    a.add_argument("--name", help="profile a specific researcher")
    a.add_argument("--topic", help="rank influential authors for a topic")
    a.add_argument("--topic-local", action="store_true",
                   help="use local cache instead of fresh search for --topic")
    a.add_argument("--papers", type=int, default=20,
                   help="how many papers to aggregate for --topic")
    a.add_argument("--influencers", type=int, default=10)
    a.add_argument("--no-embeddings", action="store_true")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_author)

    c = sub.add_parser("config", help="show resolved config")
    c.set_defaults(func=cmd_config)

    st = sub.add_parser("stats", help="repository stats")
    st.set_defaults(func=cmd_stats)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
