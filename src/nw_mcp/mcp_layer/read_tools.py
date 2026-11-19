"""Read-only MCP tools (Phase 1 core).

Implements the five core tool families from the plan: info
(``get_project_info``), tree (``list_tree``), outline (``get_outline``),
read (``read_document``, ``read_section``) and search (``search_text``).
All are registered with ``readOnlyHint: True``.

Conventions:

- Tool functions receive the server-side :class:`Config` through a
  closure when registered; client-callable arguments are only the
  documented tool parameters, never configuration.
- Expected errors (:class:`~nw_mcp.errors.NwMcpError` and argument
  validation) are returned as ``{"error": message}`` so clients can
  self-correct; unexpected exceptions propagate (server bugs).
- Every output is bounded by ``Config.max_chars``: text is paginated with
  ``offset``/``next_offset``, lists are truncated with a ``truncated`` flag.
- Trash is never included; Archive follows ``NW_MCP_INCLUDE_ARCHIVE``.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from nw_mcp import __version__
from nw_mcp.config import Config
from nw_mcp.constants import SERVER_NAME
from nw_mcp.domain import tags as tags_domain
from nw_mcp.domain.outline import OutlineEntry, build_outline
from nw_mcp.errors import AmbiguousTitleError, NwMcpError
from nw_mcp.storage.documents import Heading, ParsedDocument, count_words, section_text
from nw_mcp.storage.project import Project

MAX_RESULTS_CAP = 100
SNIPPET_MAX_CHARS = 200

_LEVELS = (1, 2, 3, 4)


# --- shared helpers ----------------------------------------------------------


def _server_info(config: Config) -> dict[str, Any]:
    return {
        "name": SERVER_NAME,
        "version": __version__,
        "allow_write": config.allow_write,
    }


def _error(message: str) -> dict[str, Any]:
    return {"error": message}


def _entries_within(
    entries: list[dict[str, Any]], max_chars: int
) -> tuple[list[dict[str, Any]], bool]:
    """Trim an entry list so its JSON stays under ``max_chars``."""
    kept: list[dict[str, Any]] = []
    used = 2  # the "[]" brackets
    for entry in entries:
        size = len(json.dumps(entry, ensure_ascii=False)) + 1
        if kept and used + size > max_chars:
            return kept, True
        kept.append(entry)
        used += size
    return kept, False


def _heading_for_line(doc: ParsedDocument, line_index: int) -> str | None:
    """Title of the heading section containing the 0-based line index."""
    current: str | None = None
    for section in doc.sections:
        if section.start_line > line_index:
            break
        if section.heading is not None:
            current = section.heading.title
    return current


def _resolve_item(project: Project, handle: str | None, title: str | None):
    """Resolve a FILE item by handle or exact title (case-insensitive)."""
    if handle is not None:
        item = project.item(handle)
        if item.item_type != "FILE":
            raise NwMcpError(f"'{item.name}' is a {item.item_type}, not a document.")
        return item
    if title is not None:
        matches = [
            candidate
            for candidate in project.items()
            if candidate.item_type == "FILE" and candidate.name.lower() == title.lower()
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            candidates = [f"{m.name} ({m.handle})" for m in matches]
            raise AmbiguousTitleError(title, candidates)
        raise NwMcpError(f"No document titled '{title}'. Use list_tree to find handles.")
    raise NwMcpError("Provide either 'handle' or 'title'.")


# --- tool 1: get_project_info -------------------------------------------------


def get_project_info(config: Config) -> dict[str, Any]:
    """Report project metadata, counts, targets, and lock status."""
    try:
        project = Project(config.project_path)
        parsed = project.load()
    except NwMcpError as exc:
        return {"server": _server_info(config), "project": None, "error": str(exc)}

    items = parsed.items
    by_type = Counter(item.item_type for item in items)
    by_class = Counter(item.item_class for item in items)

    return {
        "server": _server_info(config),
        "project": {
            "path": str(project.path),
            "title": parsed.meta.name,
            "author": parsed.meta.author,
            "project_id": parsed.meta.project_id,
            "app_version": parsed.meta.app_version,
            "file_version": parsed.meta.file_version,
            "word_counts": {
                "novel_words": parsed.novel_words,
                "notes_words": parsed.notes_words,
                "novel_chars": parsed.novel_chars,
                "notes_chars": parsed.notes_chars,
            },
            "targets": {
                "project": parsed.project_target,
                "mode": parsed.project_target_mode,
                "daily": parsed.daily_target,
                "skip_roots_count": len(parsed.target_skip_roots),
            },
            "items": {
                "total": len(items),
                "documents": by_type.get("FILE", 0),
                "folders": by_type.get("FOLDER", 0),
                "roots": by_type.get("ROOT", 0),
                "by_class": dict(sorted(by_class.items())),
            },
            "status_labels": [label.label for label in parsed.status_labels],
            "importance_labels": [label.label for label in parsed.importance_labels],
            "locked_by_novelwriter": project.locked,
        },
    }


# --- tool 2: list_tree ---------------------------------------------------------


def list_tree(
    config: Config, root: str | None = None, item_class: str | None = None
) -> dict[str, Any]:
    """Return the project tree, optionally limited to a root or class."""
    try:
        project = Project(config.project_path)
        items = project.items()
        root_item = project.item(root) if root is not None else None
    except NwMcpError as exc:
        return _error(str(exc))

    if item_class is not None:
        wanted = item_class.upper()
        flat = [
            {
                "handle": item.handle,
                "label": item.name,
                "parent": item.parent,
                "type": item.item_type,
                "item_class": item.item_class,
                "layout": item.layout,
                "status_label": project.status_label(item.status),
            }
            for item in items
            if item.item_class.upper() == wanted
        ]
        bounded, truncated = _entries_within(flat, config.max_chars)
        return {"tree": bounded, "item_count": len(flat), "truncated": truncated}

    children: dict[str, list] = {}
    for item in items:
        if item.parent is not None:
            children.setdefault(item.parent, []).append(item)

    def node(item) -> dict[str, Any]:
        return {
            "handle": item.handle,
            "label": item.name,
            "type": item.item_type,
            "item_class": item.item_class,
            "layout": item.layout,
            "status_label": project.status_label(item.status),
            "children": [node(child) for child in children.get(item.handle, [])],
        }

    if root_item is not None:
        tree = [node(root_item)]
    else:
        tree = [node(item) for item in items if item.parent is None]

    bounded, truncated = _entries_within(tree, config.max_chars)
    return {"tree": bounded, "item_count": len(items), "truncated": truncated}


# --- tool 3: get_outline --------------------------------------------------------


def _outline_entry(entry: OutlineEntry) -> dict[str, Any]:
    return {
        "handle": entry.handle,
        "label": entry.label,
        "root_handle": entry.root_handle,
        "root_label": entry.root_label,
        "level": entry.level,
        "title": entry.title,
        "marker": entry.marker,
        "keywords": {key: list(values) for key, values in entry.keywords.items()},
        "synopsis": entry.synopsis,
        "word_count": entry.word_count,
        "char_count": entry.char_count,
    }


def get_outline(
    config: Config, root: str | None = None, level: int | None = None
) -> dict[str, Any]:
    """Return novel headings in order, with synopses and metadata."""
    if level is not None and level not in _LEVELS:
        return _error(
            f"'level' must be one of {list(_LEVELS)} (1=part, 2=chapter, 3=scene, 4=section)."
        )

    try:
        project = Project(config.project_path)
        entries = build_outline(project, include_archive=config.include_archive)
        root_item = project.item(root) if root is not None else None
    except NwMcpError as exc:
        return _error(str(exc))

    if root_item is not None:
        entries = [entry for entry in entries if entry.root_handle == root_item.handle]
    if level is not None:
        entries = [entry for entry in entries if entry.level == level]

    serialized = [_outline_entry(entry) for entry in entries]
    bounded, truncated = _entries_within(serialized, config.max_chars)
    return {
        "outline": bounded,
        "entry_count": len(serialized),
        "truncated": truncated,
        "include_archive": config.include_archive,
    }


# --- tool 4: read_document ------------------------------------------------------


def read_document(
    config: Config,
    handle: str | None = None,
    title: str | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """Return the full text of one document, paginated to max_chars."""
    if offset < 0:
        return _error("'offset' must be >= 0.")

    try:
        project = Project(config.project_path)
        item = _resolve_item(project, handle, title)
        doc = project.document(item.handle)
    except NwMcpError as exc:
        return _error(str(exc))

    text = "\n".join(doc.body_lines)
    start = min(offset, len(text))
    end = min(start + config.max_chars, len(text))
    chunk = text[start:end]
    next_offset = end if end < len(text) else None

    return {
        "handle": item.handle,
        "label": item.name,
        "text": chunk,
        "offset": start,
        "next_offset": next_offset,
        "total_chars": len(text),
        "truncated": next_offset is not None,
    }


# --- tool 5a: read_section --------------------------------------------------------


def read_section(config: Config, handle: str, heading: str | None = None) -> dict[str, Any]:
    """Return the text of one heading section of a document."""
    try:
        project = Project(config.project_path)
        item = _resolve_item(project, handle, None)
        doc = project.document(item.handle)
    except NwMcpError as exc:
        return _error(str(exc))

    sections = [s for s in doc.sections if s.heading is not None]
    if not sections:
        return _error(f"Document '{item.name}' has no heading sections.")

    if heading is None:
        chosen = sections[0]
    else:
        needle = heading.casefold()
        hits = [s for s in sections if needle in s.heading.title.casefold()]
        if not hits:
            titles = [s.heading.title for s in sections]
            return _error(f"No section matching '{heading}' in '{item.name}'. Headings: {titles}")
        if len(hits) > 1:
            titles = [s.heading.title for s in hits]
            return _error(
                f"'{heading}' matches multiple sections in '{item.name}': {titles}. "
                "Use a more specific heading text."
            )
        chosen = hits[0]

    index = doc.sections.index(chosen)
    heading_data = chosen.heading
    assert heading_data is not None  # sections list is heading-filtered
    text = section_text(doc, index)
    words, chars = count_words(text.splitlines()[1:])
    truncated = len(text) > config.max_chars

    return {
        "handle": item.handle,
        "label": item.name,
        "heading": {
            "level": heading_data.level,
            "title": heading_data.title,
            "marker": heading_data.marker,
        },
        "text": text[: config.max_chars],
        "truncated": truncated,
        "word_count": words,
        "char_count": chars,
    }


# --- tool 5b: search_text ---------------------------------------------------------


def search_text(
    config: Config,
    query: str,
    regex: bool = False,
    max_results: int = 20,
) -> dict[str, Any]:
    """Search document text; returns short snippets with context."""
    if not query or not query.strip():
        return _error("'query' must not be empty.")
    if max_results < 1:
        return _error("'max_results' must be >= 1.")
    max_results = min(max_results, MAX_RESULTS_CAP)

    pattern = None
    if regex:
        try:
            pattern = re.compile(query, re.IGNORECASE)
        except re.error as exc:
            return _error(f"Invalid regular expression: {exc}")

    try:
        project = Project(config.project_path)
    except NwMcpError as exc:
        return _error(str(exc))

    needle = query.casefold()
    matches: list[dict[str, Any]] = []
    total = 0

    for item in project.items():
        if item.item_type != "FILE" or item.item_class == "TRASH":
            continue
        if item.item_class == "ARCHIVE" and not config.include_archive:
            continue

        doc = project.document(item.handle)
        for line_no, line in enumerate(doc.body_lines, start=1):
            if pattern is not None:
                if not pattern.search(line):
                    continue
            elif needle not in line.casefold():
                continue

            total += 1
            if len(matches) >= max_results:
                continue
            matches.append(
                {
                    "handle": item.handle,
                    "label": item.name,
                    "heading": _heading_for_line(doc, line_no - 1),
                    "line_number": line_no,
                    "snippet": line.strip()[:SNIPPET_MAX_CHARS],
                }
            )

    bounded, bounded_truncated = _entries_within(matches, config.max_chars)
    return {
        "query": query,
        "regex": regex,
        "matches": bounded,
        "total_matches": total,
        "truncated": bounded_truncated or total > len(matches),
    }


# --- tool 6: list_tags -----------------------------------------------------------


def _heading_dict(heading: Heading | None) -> dict[str, Any] | None:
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
        "heading": _heading_dict(definition.heading),
    }


def _reference_dict(reference) -> dict[str, Any]:
    return {
        "tag": reference.tag,
        "keywords": list(reference.keywords),
        "handle": reference.handle,
        "label": reference.label,
        "root_label": reference.root_label,
        "heading": _heading_dict(reference.heading),
    }


def list_tags(config: Config, item_class: str | None = None) -> dict[str, Any]:
    """Return all defined tags grouped by category, with definition sites."""
    try:
        project = Project(config.project_path)
        index = tags_domain.build_tag_index(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return _error(str(exc))

    entries = []
    for defs in index.definitions.values():
        entry = _definition_dict(defs[0])
        if len(defs) > 1:
            entry["ambiguous"] = True  # duplicate definitions; get_tag reports the candidates
        entries.append(entry)

    if item_class is not None:
        wanted = item_class.upper()
        entries = [entry for entry in entries if entry["category"] == wanted]

    bounded, truncated = _entries_within(entries, config.max_chars)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in bounded:
        grouped.setdefault(entry["category"], []).append(entry)

    return {
        "tags": grouped,
        "tag_count": len(entries),
        "truncated": truncated,
        "include_archive": config.include_archive,
    }


# --- tool 7: get_tag ---------------------------------------------------------------


def get_tag(config: Config, tag: str, include_mentions: bool = False) -> dict[str, Any]:
    """Return one tag's definition site, defining document text and references."""
    if not tag or not tag.strip():
        return _error("'tag' must not be empty.")

    try:
        project = Project(config.project_path)
        lookup = tags_domain.get_tag(
            project,
            tag,
            include_mentions=include_mentions,
            include_archive=config.include_archive,
        )
    except NwMcpError as exc:
        return _error(str(exc))

    if lookup.ambiguous:
        return {
            "tag": lookup.tag,
            "ambiguous": True,
            "candidates": [_definition_dict(candidate) for candidate in lookup.candidates],
            "note": (
                f"Tag '{lookup.tag}' is defined {len(lookup.candidates)} times. "
                "Each candidate lists its definition site."
            ),
        }

    definition = lookup.definition
    assert definition is not None  # non-ambiguous lookups always carry one

    doc = project.document(definition.handle)
    text = "\n".join(doc.body_lines)
    start, end = 0, min(config.max_chars, len(text))
    next_offset = end if end < len(text) else None

    references = [_reference_dict(ref) for ref in lookup.references]
    bounded_refs, refs_truncated = _entries_within(references, config.max_chars)

    result: dict[str, Any] = {
        "tag": definition.tag,
        "name": definition.name,
        "display_name": definition.display_name,
        "category": definition.category,
        "definition": _definition_dict(definition),
        "document": {
            "handle": definition.handle,
            "label": definition.label,
            "text": text[start:end],
            "next_offset": next_offset,
            "total_chars": len(text),
        },
        "references": bounded_refs,
        "reference_count": len(references),
        "truncated": next_offset is not None or refs_truncated,
        "include_mentions": include_mentions,
    }
    return result


# --- tool 8: find_scenes ------------------------------------------------------------

_SCENE_FILTERS = (
    "pov",
    "focus",
    "char",
    "location",
    "plot",
    "time",
    "object",
    "entity",
    "custom",
    "mention",
    "story",
)


def find_scenes(
    config: Config,
    pov: str | None = None,
    focus: str | None = None,
    char: str | None = None,
    location: str | None = None,
    plot: str | None = None,
    time: str | None = None,
    object: str | None = None,
    entity: str | None = None,
    custom: str | None = None,
    mention: str | None = None,
    story: str | None = None,
) -> dict[str, Any]:
    """Return outline entries matching all given reference-keyword filters."""
    requested = {
        key: value
        for key, value in (
            ("pov", pov),
            ("focus", focus),
            ("char", char),
            ("location", location),
            ("plot", plot),
            ("time", time),
            ("object", object),
            ("entity", entity),
            ("custom", custom),
            ("mention", mention),
            ("story", story),
        )
        if value is not None
    }
    blank = [key for key, value in requested.items() if not value.strip()]
    if blank:
        return _error(f"Filter values must not be blank: {', '.join(blank)}.")
    if not requested:
        return _error("Provide at least one filter: " + ", ".join(_SCENE_FILTERS) + ".")

    try:
        project = Project(config.project_path)
        entries = tags_domain.find_scenes(
            project, requested, include_archive=config.include_archive
        )
    except NwMcpError as exc:
        return _error(str(exc))

    serialized = [_outline_entry(entry) for entry in entries]
    bounded, truncated = _entries_within(serialized, config.max_chars)
    return {
        "filters": requested,
        "scenes": bounded,
        "match_count": len(serialized),
        "truncated": truncated,
        "include_archive": config.include_archive,
    }
