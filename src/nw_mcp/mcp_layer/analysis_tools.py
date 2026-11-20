"""Analysis MCP tools (Phase 3).

Thin wrappers over :mod:`nw_mcp.domain.analysis`: ``continuity_report``,
``character_timeline``, ``pov_distribution`` and ``word_count_report``.
All are registered with ``readOnlyHint: True`` and bound by
``Config.max_chars`` like every other tool: list sections are trimmed
with a ``truncated`` flag, while the ``*_count`` fields always reflect
the full (pre-truncation) data.
"""

from __future__ import annotations

from typing import Any

from nw_mcp.config import Config
from nw_mcp.domain import analysis as analysis_domain
from nw_mcp.errors import NwMcpError
from nw_mcp.mcp_layer.read_tools import _entries_within, _error
from nw_mcp.storage.project import Project


def continuity_report(config: Config) -> dict[str, Any]:
    """Audit the project: undefined/unused/duplicate tags, POV and synopsis gaps."""
    try:
        project = Project(config.project_path)
        report = analysis_domain.continuity_report(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return _error(str(exc))

    bounded, truncated = {}, False
    for key in ("unused_tags", "duplicate_tags", "scenes_without_pov", "missing_synopses"):
        bounded[key], truncated = _entries_within(report[key], config.max_chars)
    undefined = {}
    undefined_truncated = False
    for keyword, entries in sorted(report["undefined_references"].items()):
        kept, hit = _entries_within(entries, config.max_chars)
        undefined[keyword] = kept
        undefined_truncated = undefined_truncated or hit

    return {
        "undefined_references": undefined,
        "undefined_count": report["undefined_count"],
        "unused_tags": bounded["unused_tags"],
        "unused_count": report["unused_count"],
        "duplicate_tags": bounded["duplicate_tags"],
        "duplicate_count": report["duplicate_count"],
        "scenes_without_pov": bounded["scenes_without_pov"],
        "scenes_without_pov_count": report["scenes_without_pov_count"],
        "missing_synopses": bounded["missing_synopses"],
        "missing_synopses_count": report["missing_synopses_count"],
        "outline_entries": report["outline_entries"],
        "truncated": truncated or undefined_truncated,
        "include_archive": config.include_archive,
    }


def character_timeline(config: Config, tag: str, include_mentions: bool = True) -> dict[str, Any]:
    """One character's (or any tag's) appearances in story order."""
    if not tag or not tag.strip():
        return _error("'tag' must not be empty.")

    try:
        project = Project(config.project_path)
        result = analysis_domain.character_timeline(
            project,
            tag,
            include_mentions=include_mentions,
            include_archive=config.include_archive,
        )
    except NwMcpError as exc:
        return _error(str(exc))

    appearances, truncated = _entries_within(result["appearances"], config.max_chars)
    return {
        **result,
        "appearances": appearances,
        "appearance_count": result["summary"]["appearances"],
        "truncated": truncated,
        "include_archive": config.include_archive,
    }


def pov_distribution(config: Config) -> dict[str, Any]:
    """Per-POV-character counts plus headings without their own POV."""
    try:
        project = Project(config.project_path)
        result = analysis_domain.pov_distribution(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return _error(str(exc))

    povs, povs_truncated = _entries_within(result["povs"], config.max_chars)
    without, without_truncated = _entries_within(result["scenes_without_pov"], config.max_chars)
    return {
        "povs": povs,
        "scenes_without_pov": without,
        "summary": result["summary"],
        "truncated": povs_truncated or without_truncated,
        "include_archive": config.include_archive,
    }


def word_count_report(config: Config) -> dict[str, Any]:
    """Word counts by root/status/outline level, compared with targets."""
    try:
        project = Project(config.project_path)
        report = analysis_domain.word_count_report(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return _error(str(exc))

    outline, outline_truncated = _entries_within(report["outline"], config.max_chars)
    roots, roots_truncated = _entries_within(report["by_root"], config.max_chars)
    statuses, status_truncated = _entries_within(report["by_status"], config.max_chars)

    return {
        "computed": report["computed"],
        "recorded": report["recorded"],
        "target": report["target"],
        "skip_roots": report["skip_roots"],
        "by_root": roots,
        "by_status": statuses,
        "outline": outline,
        "outline_word_sum": report["outline_word_sum"],
        "unsectioned_novel_words": report["unsectioned_novel_words"],
        "truncated": outline_truncated or roots_truncated or status_truncated,
        "include_archive": config.include_archive,
    }
