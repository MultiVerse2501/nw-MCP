"""Continuity and consistency analysis (Phase 3).

Read-only reports over the parsed project: continuity problems (undefined
and unused tags, duplicate tags, scenes without POV, missing synopses), a
character's appearances in story order, POV distribution, and word counts
compared with targets. These functions have no MCP dependencies; the MCP
layer wraps them.

Conventions (settled by the Phase 3 probe against the Sample Project,
staged-plan/tools/phase3_probe.py):

- **Word counts are prose-only**: whitespace-split words of body lines,
  excluding heading lines and ``@``/``%`` metadata lines -- the same
  measure every outline entry reports. novelWriter's own counts include
  headings and split words slightly differently, so computed totals
  diverge from the recorded ``novelWords``/``notesWords`` by roughly one
  percent (documented in COMPATIBILITY.md); reports therefore return
  *both* the computed and the recorded numbers.
- **Novel vs notes**: novel prose = FILE items with layout DOCUMENT under
  NOVEL roots (including heading-less documents such as an untitled
  preface); notes = every other counted file (all NOTE layouts plus
  TEMPLATE files), Trash never, Archive only when included.
- **No keyword inheritance**, consistent with the tag index: a heading's
  POV is its own ``@pov`` only. Reports list headings with prose but no
  own POV instead of guessing.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from nw_mcp.domain.outline import SYNOPSIS_CLASSES, OutlineEntry, build_outline
from nw_mcp.domain.tags import build_tag_index
from nw_mcp.errors import TagNotFoundError
from nw_mcp.storage.documents import count_words, section_body_lines
from nw_mcp.storage.project import Project

# --- shared helpers -------------------------------------------------------------


def _heading_dict(entry: OutlineEntry) -> dict[str, Any]:
    return {"level": entry.level, "title": entry.title, "marker": entry.marker}


def _lite_entry(entry: OutlineEntry) -> dict[str, Any]:
    """Compact outline-entry shape for report lines."""
    return {
        "handle": entry.handle,
        "label": entry.label,
        "root_label": entry.root_label,
        "level": entry.level,
        "title": entry.title,
        "word_count": entry.word_count,
    }


def _section_synopsis(project: Project, handle: str, section_index: int) -> str | None:
    """The ``%Synopsis``/``%Short`` text of one document section."""
    section = project.document(handle).sections[section_index]
    for wanted in SYNOPSIS_CLASSES:
        for comment in section.comments:
            if comment.class_ == wanted:
                return comment.text
    return None


# --- continuity report ------------------------------------------------------------


def continuity_report(project: Project, *, include_archive: bool = False) -> dict[str, Any]:
    """Audit the project for continuity gaps.

    Returns grouped, sorted lists so repeated calls diff cleanly:
    undefined tag references (referenced but never defined, grouped by
    reference keyword), unused tags (defined but never referenced),
    duplicate tag definitions, headings carrying prose without their own
    ``@pov``, and headings with prose but no ``%Synopsis``.
    """
    index = build_tag_index(project, include_archive=include_archive)
    outline = build_outline(project, include_archive=include_archive)

    undefined: dict[str, list[dict[str, Any]]] = {}
    for ref in index.undefined:
        undefined.setdefault(ref.keyword, []).append(
            {
                "tag": ref.tag,
                "handle": ref.handle,
                "label": ref.label,
                "heading": _heading_from_parts(ref.heading),
            }
        )

    referenced = {ref.tag for ref in index.references}
    unused_tags = [
        _definition_dict(defs[0])
        for name, defs in sorted(index.definitions.items())
        if name not in referenced
    ]
    duplicate_tags = [
        {"tag": name, "definitions": [_definition_dict(d) for d in defs]}
        for name, defs in sorted(index.definitions.items())
        if len(defs) > 1
    ]

    without_pov = [
        _lite_entry(entry)
        for entry in outline
        if entry.word_count > 0 and "pov" not in entry.keywords
    ]
    missing_synopsis = [
        _lite_entry(entry) for entry in outline if entry.word_count > 0 and entry.synopsis is None
    ]

    return {
        "undefined_references": undefined,
        "undefined_count": len(index.undefined),
        "unused_tags": unused_tags,
        "unused_count": len(unused_tags),
        "duplicate_tags": duplicate_tags,
        "duplicate_count": len(duplicate_tags),
        "headings_without_pov": without_pov,
        "headings_without_pov_count": len(without_pov),
        "missing_synopses": missing_synopsis,
        "missing_synopses_count": len(missing_synopsis),
        "outline_entries": len(outline),
    }


def _heading_from_parts(heading) -> dict[str, Any] | None:
    if heading is None:
        return None
    return {"level": heading.level, "title": heading.title, "marker": heading.marker}


def _definition_dict(definition) -> dict[str, Any]:
    return {
        "tag": definition.tag,
        "name": definition.name,
        "display_name": definition.display_name,
        "category": definition.category,
        "handle": definition.handle,
        "label": definition.label,
        "root_label": definition.root_label,
    }


# --- character timeline ------------------------------------------------------------


def character_timeline(
    project: Project,
    character_tag: str,
    *,
    include_mentions: bool = True,
    include_archive: bool = False,
) -> dict[str, Any]:
    """One tag's appearances in story order, with roles and locations.

    Works for any defined tag (the interesting data is the same), but is
    aimed at characters: each appearance carries the reference keywords
    (``pov``/``focus``/``char``/``mention``/...), the section's
    ``@location`` and ``@plot`` values, its synopsis and its prose word
    count. Mentions are included by default (a timeline wants "talked
    about" too); set ``include_mentions=False`` for presence only.
    """
    index = build_tag_index(project, include_archive=include_archive)
    key = character_tag.strip().casefold()
    defs = index.definitions.get(key, [])
    if not defs:
        raise TagNotFoundError(character_tag)

    definition = defs[0]
    if len(defs) > 1:
        return {
            "tag": key,
            "ambiguous": True,
            "candidates": [_definition_dict(d) for d in defs],
            "note": (
                f"Tag '{key}' is defined {len(defs)} times; disambiguate "
                "before building a timeline."
            ),
            "appearances": [],
        }

    refs = [ref for ref in index.references if ref.tag == key]
    if not include_mentions:
        refs = [ref for ref in refs if any(kw != "mention" for kw in ref.keywords)]

    appearances = [_appearance(project, ref) for ref in refs]
    roles: Counter[str] = Counter()
    locations: dict[str, str] = {}  # casefolded -> authored spelling
    for appearance in appearances:
        for role in appearance["roles"]:
            roles[role] += 1
        for location in appearance["locations"]:
            locations.setdefault(location.casefold(), location)

    return {
        "tag": key,
        "ambiguous": False,
        "name": definition.name,
        "display_name": definition.display_name,
        "category": definition.category,
        "definition": {
            "handle": definition.handle,
            "label": definition.label,
            "root_label": definition.root_label,
            "heading": _heading_from_parts(definition.heading),
        },
        "appearances": appearances,
        "summary": {
            "appearances": len(appearances),
            "roles": dict(sorted(roles.items())),
            "locations": [locations[k] for k in sorted(locations)],
        },
        "include_mentions": include_mentions,
    }


def _appearance(project: Project, ref) -> dict[str, Any]:
    """One timeline entry: the referenced section with its own metadata."""
    doc = project.document(ref.handle)
    section = doc.sections[ref.heading_index]
    lines = section_body_lines(doc, ref.heading_index)
    if section.heading is not None:
        lines = lines[1:]  # exclude the heading line, like outline entries
    words, _chars = count_words(lines)

    return {
        "handle": ref.handle,
        "label": ref.label,
        "root_label": ref.root_label,
        "level": section.heading.level if section.heading is not None else 0,
        "title": section.heading.title if section.heading is not None else None,
        "marker": section.heading.marker if section.heading is not None else False,
        "roles": list(ref.keywords),
        "locations": list(section.keywords.get("location", ())),
        "plots": list(section.keywords.get("plot", ())),
        "synopsis": _section_synopsis(project, ref.handle, ref.heading_index),
        "word_count": words,
    }


# --- POV distribution ---------------------------------------------------------------


def pov_distribution(project: Project, *, include_archive: bool = False) -> dict[str, Any]:
    """Per-POV-character entry and word counts, plus POV-less headings.

    Grouping is by ``@pov`` value only -- a heading's POV is its own,
    never inherited from its chapter. POV characters appear in
    first-appearance (story) order; ``chapters`` is the enclosing chapter
    (or the entry itself at chapter level) in first-seen order.
    """
    outline = build_outline(project, include_archive=include_archive)
    index = build_tag_index(project, include_archive=include_archive)
    known: dict[str, tuple[str, str]] = {
        name: (defs[0].display_name, defs[0].category) for name, defs in index.definitions.items()
    }

    grouped: dict[str, dict[str, Any]] = {}
    chapter: str | None = None
    with_pov = 0
    for entry in outline:
        if entry.level == 1:
            chapter = None
        elif entry.level == 2:
            chapter = entry.title

        pov_values = entry.keywords.get("pov", ())
        if pov_values:
            with_pov += 1
        chapter_name = chapter if entry.level > 2 else (entry.title if entry.level == 2 else None)
        for value in pov_values:
            key = value.casefold()
            record = grouped.get(key)
            if record is None:
                display, category = known.get(key, (None, None))
                record = {
                    "tag": key,
                    "name": value,
                    "display_name": display,
                    "category": category,
                    "entries": 0,
                    "word_count": 0,
                    "chapters": [],
                    "levels": Counter(),
                }
                grouped[key] = record
            record["entries"] += 1
            record["word_count"] += entry.word_count
            record["levels"][entry.level] += 1
            if chapter_name is not None and chapter_name not in record["chapters"]:
                record["chapters"].append(chapter_name)

    povs = []
    for record in grouped.values():
        record["levels"] = {str(level): count for level, count in sorted(record["levels"].items())}
        povs.append(record)

    without_pov = [
        _lite_entry(entry)
        for entry in outline
        if entry.word_count > 0 and "pov" not in entry.keywords
    ]
    return {
        "povs": povs,
        "headings_without_pov": without_pov,
        "summary": {
            "pov_characters": len(povs),
            "entries_with_pov": with_pov,
            "entries_without_pov": len(without_pov),
            "outline_entries": len(outline),
        },
    }


# --- word-count report ----------------------------------------------------------------


def word_count_report(project: Project, *, include_archive: bool = False) -> dict[str, Any]:
    """Word counts by file class, status and outline level, vs targets.

    Totals are computed from parsed text (prose-only; see module
    docstring) and reported next to the numbers recorded in the project
    file. Target progress counts novel prose only, minus roots listed in
    ``targetSkipRoots``. The outline section carries each entry's own
    words and the roll-up over its descendants (scenes into chapters,
    chapters into partitions).
    """
    parsed = project.load()
    novel_roots = {
        item.handle
        for item in project.items()
        if item.item_type == "ROOT" and item.item_class == "NOVEL"
    }
    skipped_roots = frozenset(parsed.target_skip_roots)

    novel_words = novel_chars = notes_words = notes_chars = 0
    counted = 0
    by_root: dict[str, dict[str, Any]] = {}
    by_status: dict[str, dict[str, Any]] = {}
    files: list[tuple[Any, int, int, bool]] = []

    for item in project.items():
        if item.item_type != "FILE" or item.item_class == "TRASH":
            continue
        if item.item_class == "ARCHIVE" and not include_archive:
            continue
        doc = project.document(item.handle)
        lines = [line for line in doc.body_lines if not line.startswith(("#", "@", "%"))]
        words, chars = count_words(lines)
        counted += 1

        root_handle = item.root or ""
        is_novel = root_handle in novel_roots and item.layout == "DOCUMENT"
        skipped = root_handle in skipped_roots
        if is_novel:
            novel_words += words
            novel_chars += chars
        else:
            notes_words += words
            notes_chars += chars

        root_entry = by_root.setdefault(
            root_handle,
            {
                "handle": root_handle,
                "label": None,
                "novel_words": 0,
                "notes_words": 0,
                "documents": 0,
                "skipped": skipped,
            },
        )
        if is_novel:
            root_entry["novel_words"] += words
        else:
            root_entry["notes_words"] += words
        root_entry["documents"] += 1

        status = project.status_label(item.status) or "(none)"
        status_entry = by_status.setdefault(
            status, {"status": status, "documents": 0, "novel_words": 0, "notes_words": 0}
        )
        status_entry["documents"] += 1
        if is_novel:
            status_entry["novel_words"] += words
        else:
            status_entry["notes_words"] += words

        files.append((item, words, chars, is_novel))

    # Root labels (a skipped root may have no counted files at all).
    for item in project.items():
        if item.item_type == "ROOT" and item.handle in by_root:
            by_root[item.handle]["label"] = item.name
    for item in parsed.target_skip_roots:
        if item not in by_root:
            by_root[item] = {
                "handle": item,
                "label": next((r.name for r in project.items() if r.handle == item), None),
                "novel_words": 0,
                "notes_words": 0,
                "documents": 0,
                "skipped": True,
            }

    toward = sum(
        words
        for item, words, _chars, is_novel in files
        if is_novel and item.root not in skipped_roots
    )
    target = parsed.project_target  # 0 or None = unset (novelWriter stores 0)
    progress: dict[str, Any] = {
        "novel_words_toward_target": toward,
        "project_target": target,
        "mode": parsed.project_target_mode,
        "remaining": target - toward if target else None,
        "percent": round(toward / target * 100, 1) if target else None,
        "daily_target": parsed.daily_target,
    }

    outline = build_outline(project, include_archive=include_archive)
    rolled = _rollup_words(outline)
    outline_rows = []
    partition = chapter = None
    for entry, total in zip(outline, rolled, strict=True):
        if entry.level == 1:
            partition, chapter = entry.title, None
        elif entry.level == 2:
            chapter = entry.title
        chapter_name = chapter if entry.level > 2 else (entry.title if entry.level == 2 else None)
        outline_rows.append(
            {
                "handle": entry.handle,
                "label": entry.label,
                "root_label": entry.root_label,
                "level": entry.level,
                "title": entry.title,
                "partition": partition if entry.level > 1 else entry.title,
                "chapter": chapter_name,
                "own_words": entry.word_count,
                "total_words": total,
            }
        )

    outline_sum = sum(entry.word_count for entry in outline)
    return {
        "computed": {
            "novel_words": novel_words,
            "novel_chars": novel_chars,
            "notes_words": notes_words,
            "notes_chars": notes_chars,
            "documents": counted,
        },
        "recorded": {
            "novel_words": parsed.novel_words,
            "novel_chars": parsed.novel_chars,
            "notes_words": parsed.notes_words,
            "notes_chars": parsed.notes_chars,
        },
        "target": progress,
        "skip_roots": [
            {"handle": handle, "label": by_root.get(handle, {}).get("label")}
            for handle in parsed.target_skip_roots
        ],
        "by_root": sorted(by_root.values(), key=lambda entry: entry["handle"] or ""),
        "by_status": sorted(by_status.values(), key=lambda entry: entry["status"]),
        "outline": outline_rows,
        "outline_word_sum": outline_sum,
        "unsectioned_novel_words": novel_words - outline_sum,
    }


def _rollup_words(entries: list[OutlineEntry]) -> list[int]:
    """Total words per entry: own prose plus all descendants.

    Walks the flat outline keeping a stack of open ancestors; every
    entry's own words are added to itself and every ancestor still open.
    """
    totals = [0] * len(entries)
    stack: list[int] = []
    for index, entry in enumerate(entries):
        while stack and entries[stack[-1]].level >= entry.level:
            stack.pop()
        for ancestor in stack:
            totals[ancestor] += entry.word_count
        totals[index] += entry.word_count
        stack.append(index)
    return totals
