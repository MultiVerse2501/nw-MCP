"""Novel outline construction (Phase 1/2).

Builds the novel outline -- parts, chapters and scenes in project order,
with synopses and POV -- from the parsed project. Trash and Archive roots
are excluded unless explicitly included.

The outline-first design (project plan, section 2) keeps the AI's context
small: consumers should be able to reason about the novel from synopses
and metadata before ever loading full text.
"""

from __future__ import annotations

from typing import Any

from nw_mcp.storage.project import Project


def build_outline(project: Project, *, include_archive: bool = False) -> list[dict[str, Any]]:
    """Return outline entries (part/chapter/scene) in project order (Phase 1)."""
    raise NotImplementedError("Outline construction lands in Phase 1.")
