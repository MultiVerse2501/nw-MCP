"""Full-text search over project documents (Phase 1).

Plain and regex search with short snippets, bounded by ``max_chars``.
Search scope can be limited to roots/classes; Trash and Archive are
excluded by default.
"""

from __future__ import annotations

from typing import Any

from nw_mcp.storage.project import Project


def search_text(
    project: Project,
    query: str,
    *,
    regex: bool = False,
    max_results: int = 50,
) -> list[dict[str, Any]]:
    """Return matching snippets with document/heading context (Phase 1)."""
    raise NotImplementedError("Search lands in Phase 1.")
