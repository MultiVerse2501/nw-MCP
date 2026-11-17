"""Continuity and consistency analysis (Phase 3).

Read-only reports over the parsed project: continuity problems (undefined
and unused tags, scenes without POV, missing synopses), a character's
appearances in story order, POV distribution, and word counts compared
with targets. These functions have no MCP dependencies; the MCP layer
wraps them.
"""

from __future__ import annotations

from typing import Any

from nw_mcp.storage.project import Project


def continuity_report(project: Project) -> dict[str, Any]:
    """List undefined tags, unused tags, scenes with no POV, missing synopses (Phase 3)."""
    raise NotImplementedError("Continuity report lands in Phase 3.")


def character_timeline(project: Project, character_tag: str) -> list[dict[str, Any]]:
    """Return a character's appearances in story order, with locations (Phase 3)."""
    raise NotImplementedError("Character timeline lands in Phase 3.")


def pov_distribution(project: Project) -> dict[str, Any]:
    """Return scene and word counts per POV character (Phase 3)."""
    raise NotImplementedError("POV distribution lands in Phase 3.")


def word_count_report(project: Project) -> dict[str, Any]:
    """Return word counts by part, chapter and scene, compared with targets (Phase 3)."""
    raise NotImplementedError("Word count report lands in Phase 3.")
