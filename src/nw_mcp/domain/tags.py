"""Tag index (Phase 2) -- the story bible.

Collects every defined tag (``@char``, ``@location``, ``@plot``, ``@object``,
``@entity``, ``@time``, ...) from ``.nwd`` metadata lines, grouped by class,
together with where each tag is defined (its note) and where it is
referenced (scenes using it). Tags defined but unused, and tags used but
undefined, are surfaced by the continuity analysis (``domain.analysis``).
"""

from __future__ import annotations

from typing import Any

from nw_mcp.storage.project import Project


def build_tag_index(project: Project) -> dict[str, Any]:
    """Return all defined tags grouped by class, with definition sites (Phase 2)."""
    raise NotImplementedError("Tag indexing lands in Phase 2.")


def get_tag(project: Project, tag: str) -> dict[str, Any]:
    """Return the note defining ``tag`` plus every scene referencing it (Phase 2)."""
    raise NotImplementedError("Tag lookup lands in Phase 2.")
