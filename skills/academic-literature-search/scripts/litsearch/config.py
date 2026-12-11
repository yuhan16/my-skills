"""Configuration resolution.

Priority (highest first): explicit kwargs -> environment vars (LITSEARCH_*) ->
litsearch.toml (searched upward from CWD, then repo root) -> defaults.

We keep this dependency-free (tomllib is stdlib on 3.11+, with a graceful
fallback) so `litsearch config` works on a bare `uv sync`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

try:  # py311+
    import tomllib  # type: ignore
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore


def _find_repo_root(start: Path) -> Path:
    cur = start.resolve()
    for parent in [cur, *cur.parents]:
        if (parent / ".git").exists() or (parent / "litsearch.toml").exists():
            return parent
    # An independently installed skill may have no enclosing Git repository.
    for parent in cur.parents:
        if (parent / "SKILL.md").is_file():
            return parent
    return Path.cwd()


def _load_toml() -> dict[str, Any]:
    if tomllib is None:
        return {}
    here = Path.cwd()
    candidates = []
    for parent in [here, *here.parents]:
        candidates.append(parent / "litsearch.toml")
    candidates.append(_find_repo_root(Path(__file__)) / "litsearch.toml")
    for c in candidates:
        if c.is_file():
            with open(c, "rb") as fh:
                return tomllib.load(fh)
    return {}


@dataclass
class Config:
    vault_path: Path
    cache_path: Path
    semantic_scholar_api_key: Optional[str] = None
    springer_api_key: Optional[str] = None
    ieee_api_key: Optional[str] = None
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    contact_email: str = "research@example.com"  # polite-pool header for Crossref/etc.
    enabled_sources: list[str] = field(default_factory=lambda: [
        "arxiv", "semantic_scholar", "openreview", "dblp", "crossref",
    ])

    @property
    def notes_dir(self) -> Path:
        return self.vault_path / "papers"

    @property
    def authors_dir(self) -> Path:
        return self.vault_path / "authors"

    @property
    def topics_dir(self) -> Path:
        return self.vault_path / "topics"

    def ensure_dirs(self) -> None:
        for d in (self.notes_dir, self.authors_dir, self.topics_dir,
                  self.cache_path.parent):
            d.mkdir(parents=True, exist_ok=True)


def load_config(vault: Optional[str] = None, cache: Optional[str] = None) -> Config:
    toml = _load_toml()
    repo_root = _find_repo_root(Path(__file__))

    def resolve(name: str, env: str, toml_key: str, default: Any) -> Any:
        if name is not None:
            return name
        if os.environ.get(env):
            return os.environ[env]
        if toml_key in toml:
            return toml[toml_key]
        return default

    vault_path = Path(resolve(vault, "LITSEARCH_VAULT", "vault_path",
                              str(repo_root / "vault"))).expanduser()
    cache_path = Path(resolve(cache, "LITSEARCH_CACHE", "cache_path",
                              str(vault_path / ".litsearch" / "cache.db"))).expanduser()

    sources = os.environ.get("LITSEARCH_SOURCES")
    enabled = (sources.split(",") if sources
               else toml.get("enabled_sources")
               or ["arxiv", "semantic_scholar", "openreview", "dblp", "crossref"])

    return Config(
        vault_path=vault_path,
        cache_path=cache_path,
        semantic_scholar_api_key=os.environ.get("LITSEARCH_S2_API_KEY")
        or toml.get("semantic_scholar_api_key"),
        springer_api_key=os.environ.get("LITSEARCH_SPRINGER_API_KEY")
        or toml.get("springer_api_key"),
        ieee_api_key=os.environ.get("LITSEARCH_IEEE_API_KEY")
        or toml.get("ieee_api_key"),
        embedding_model=os.environ.get("LITSEARCH_EMBED_MODEL")
        or toml.get("embedding_model")
        or "sentence-transformers/all-MiniLM-L6-v2",
        contact_email=os.environ.get("LITSEARCH_EMAIL")
        or toml.get("contact_email")
        or "research@example.com",
        enabled_sources=[s.strip() for s in enabled if s.strip()],
    )
