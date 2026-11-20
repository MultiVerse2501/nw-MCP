"""Opt-in write tools (Phase 4): synopsis and metadata line edits.

Registered only when the server starts with ``NW_MCP_ALLOW_WRITE=1``
(:func:`register` is called from ``server.py``; plan section 7: write
tools must not exist at all otherwise). Both tools follow the same
safety contract on every call:

1. Validate arguments (13-hex handle, keyword allow-list, text
   invariants).
2. Version gate: opening the project refuses unsupported formats.
3. Refuse while ``nwProject.lock`` is present (novelWriter has the
   project open and may rewrite files at any moment).
4. Back up the target file to ``.mcp-backups/<timestamp>/`` (copy,
   never move).
5. Write atomically (temp file in the same folder, flush + fsync, then
   ``os.replace`` — mirroring novelWriter's own save), preserving every
   other byte of the file: line endings, BOM, trailing newline, front
   matter.
6. Re-parse and verify structural invariants (front matter untouched,
   prose of every section byte-identical, target section shows the
   change); on any failure restore the backup and report.

Prose is never touched: ``update_synopsis`` edits only the
``%Synopsis:`` line (created only when the section has no prose),
``update_metadata`` edits only ``@keyword:`` lines from a fixed
allow-list (``@tag`` is refused: tag identity and uniqueness are
novelWriter-managed). ``meta/`` is never written — the output says the
novelWriter index needs a rebuild (F9).

Risk classification (plan §6.3): both tools are "low" — line-scoped
edits to one existing document file, with no way to move or delete
lines outside the target keyword/synopsis span. Phase 5 tools
(append/replace/create) keep the same contract at higher risk.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from mcp.server.fastmcp import FastMCP

from nw_mcp.config import Config
from nw_mcp.constants import (
    BACKUP_DIR_NAME,
    CONTENT_DIR_NAME,
    DOC_FILE_EXTENSIONS,
    PROJECT_FILE_NAME,
)
from nw_mcp.errors import NwMcpError, ProjectLockedError, WriteError
from nw_mcp.storage.documents import (
    HEADING_RE,
    KEYWORD_RE,
    TYPED_COMMENT_RE,
    ParsedDocument,
    parse_document,
)
from nw_mcp.storage.lockfile import is_project_locked
from nw_mcp.storage.nwx import ItemMeta, ProjectItem, parse_project_file
from nw_mcp.storage.project import Project

# Reference keywords write tools may touch (source-of-truth-map.md,
# tags_and_references.rst). ``@tag`` is deliberately absent from this list.
WRITE_KEYWORDS: tuple[str, ...] = (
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

WRITE_MODES: tuple[str, ...] = ("replace", "add", "remove")

SYNOPSIS_PREFIX = "%Synopsis:"

INDEX_NOTE = (
    "The novelWriter index (meta/) is not rebuilt: open the project in "
    "novelWriter and rebuild the index (F9 / Tools menu) to refresh it."
)


# --- registration ------------------------------------------------------------------


def register(mcp: FastMCP, config: Config) -> None:
    """Register the Phase 4 write tools (called only when allow_write)."""

    @mcp.tool(
        name="update_synopsis",
        description=(
            "Set the %Synopsis line of one heading section: replaces the "
            "existing line, or inserts it when the section has no prose "
            "yet. Never touches prose. Refuses while novelWriter has the "
            "project open (nwProject.lock); backs the file up to "
            ".mcp-backups/ first; writes atomically. The novelWriter index "
            "is not rebuilt — rebuild it (F9) afterwards."
        ),
        annotations={"readOnlyHint": False, "destructiveHint": True},
    )
    def tool_update_synopsis(
        handle: str, text: str, heading: str | None = None
    ) -> dict[str, Any]:
        return update_synopsis(config, handle, text, heading=heading)

    @mcp.tool(
        name="update_metadata",
        description=(
            "Add, replace or remove one @keyword line in a heading "
            "section. Allowed keywords: @pov @focus @char @location @plot "
            "@time @object @entity @custom @mention @story. @tag is "
            "refused (tag identity is managed by novelWriter). mode "
            "'replace' sets the line to values, 'add' appends values to "
            "the line, 'remove' deletes it. Refuses while novelWriter has "
            "the project open; backs the file up first; writes atomically. "
            "Rebuild the novelWriter index (F9) afterwards."
        ),
        annotations={"readOnlyHint": False, "destructiveHint": True},
    )
    def tool_update_metadata(
        handle: str,
        keyword: str,
        values: list[str] | None = None,
        mode: str = "replace",
        heading: str | None = None,
    ) -> dict[str, Any]:
        return update_metadata(
            config, handle, keyword, values or [], mode=mode, heading=heading
        )

    @mcp.tool(
        name="append_to_document",
        description=(
            "Append prose paragraphs to one heading section of a document "
            "(default: the last section; pass 'heading' to choose another). "
            "The text must be prose: lines starting with '#', '@' or '%' are "
            "refused (headings and metadata have dedicated tools or belong "
            "to novelWriter). A blank line is inserted when needed so the "
            "appended text starts a new paragraph. Existing lines are never "
            "reflowed or reordered. Refuses while novelWriter has the "
            "project open (nwProject.lock); backs the file up first; writes "
            "atomically. Rebuild the novelWriter index (F9) afterwards."
        ),
        annotations={"readOnlyHint": False, "destructiveHint": True},
    )
    def tool_append_to_document(
        handle: str, text: str, heading: str | None = None
    ) -> dict[str, Any]:
        return append_to_document(config, handle, text, heading=heading)

    @mcp.tool(
        name="replace_document_text",
        description=(
            "Replace exactly one occurrence of old_text with new_text in a "
            "document's prose. Refuses when old_text matches 0 or more than "
            "1 places, touches a heading or @/% metadata line, or when "
            "new_text introduces such lines (dedicated tools exist for "
            "those). Multi-line text is matched using the file's own line "
            "endings. Refuses while novelWriter has the project open; backs "
            "the file up first; writes atomically. Rebuild the novelWriter "
            "index (F9) afterwards."
        ),
        annotations={"readOnlyHint": False, "destructiveHint": True},
    )
    def tool_replace_document_text(
        handle: str, old_text: str, new_text: str
    ) -> dict[str, Any]:
        return replace_document_text(config, handle, old_text, new_text)

    @mcp.tool(
        name="create_document",
        description=(
            "Create a new document in the project tree under an existing "
            "parent item (find handles with list_tree): writes a "
            "spec-conformant content/<handle>.md and inserts the tree entry "
            "into nwProject.nwx. layout is DOCUMENT (novel text) or NOTE; "
            "class, status and importance are inherited from the parent. "
            "The label becomes the document name and its first heading, at "
            "a level derived from the parent (one below a document parent's "
            "own level, else H1). text is optional initial prose (no "
            "'#'/@'/'%' lines). Refuses parents inside Trash and refuses "
            "while novelWriter has the project open; backs nwProject.nwx up "
            "first; writes atomically and verifies the tree. Rebuild the "
            "novelWriter index (F9) afterwards."
        ),
        annotations={"readOnlyHint": False, "destructiveHint": True},
    )
    def tool_create_document(
        parent: str, label: str, layout: str = "DOCUMENT", text: str = ""
    ) -> dict[str, Any]:
        return create_document(config, parent, label, layout=layout, text=text)


# --- tool implementations ----------------------------------------------------------


def update_synopsis(
    config: Config, handle: str, text: str, *, heading: str | None = None
) -> dict[str, Any]:
    """Set the ``%Synopsis:`` line of one heading section."""
    if not config.allow_write:
        return _error(
            "Writes are disabled: start the server with NW_MCP_ALLOW_WRITE=1 "
            "to enable them."
        )
    try:
        cleaned = _clean_line(text, what="text")
        project, item, doc_path = _prepare_write(config, handle)
        doc = parse_document(doc_path, item.handle)
        index = _pick_section(doc, item, heading)
        raw = _read_raw(doc_path)
        start, end = _section_span(doc, index)
        span = _span_lines(raw, start, end)
        new_span = _build_synopsis_span(span, cleaned)
        expectation = _expect_synopsis(cleaned)
        return _commit(
            project, item, doc_path, doc, index, raw, start, end, new_span, expectation
        )
    except NwMcpError as exc:
        return _error(str(exc))


def update_metadata(
    config: Config,
    handle: str,
    keyword: str,
    values: list[str],
    *,
    mode: str = "replace",
    heading: str | None = None,
) -> dict[str, Any]:
    """Add/replace/remove one ``@keyword:`` line of one heading section."""
    if not config.allow_write:
        return _error(
            "Writes are disabled: start the server with NW_MCP_ALLOW_WRITE=1 "
            "to enable them."
        )
    try:
        name = _clean_keyword(keyword)
        if mode not in WRITE_MODES:
            raise WriteError(f"mode must be one of {list(WRITE_MODES)}, got {mode!r}.")
        if mode == "remove":
            if values:
                raise WriteError(
                    "mode 'remove' deletes the whole @keyword line; pass no values."
                )
            expected: tuple[str, ...] = ()
            cleaned_values: list[str] = []
        else:
            cleaned_values = _clean_values(values)
            if not cleaned_values:
                raise WriteError(f"Provide at least one value for mode '{mode}'.")
            expected = tuple(cleaned_values)
        project, item, doc_path = _prepare_write(config, handle)
        doc = parse_document(doc_path, item.handle)
        index = _pick_section(doc, item, heading)
        raw = _read_raw(doc_path)
        start, end = _section_span(doc, index)
        span = _span_lines(raw, start, end)
        new_span = _build_metadata_span(span, name, cleaned_values, mode, item)
        # 'add' keeps the section's existing values before the new ones.
        existing = doc.sections[index].keywords.get(name, ())
        verify_values = expected if mode != "add" else existing + expected
        expectation = _expect_metadata(name, verify_values, mode)
        result = _commit(
            project, item, doc_path, doc, index, raw, start, end, new_span, expectation
        )
        result["keyword"] = f"@{name}"
        result["values"] = list(expected)
        result["mode"] = mode
        return result
    except NwMcpError as exc:
        return _error(str(exc))


# --- argument cleaning -------------------------------------------------------------


def _clean_line(text: str, *, what: str) -> str:
    """One line of text without line breaks (synopsis payload)."""
    cleaned = text.strip()
    if not cleaned:
        raise WriteError(f"'{what}' must not be empty.")
    if "\n" in cleaned or "\r" in cleaned:
        raise WriteError(f"'{what}' must be a single line (no line breaks).")
    return cleaned


def _clean_values(values: list[str]) -> list[str]:
    """Validate one metadata value list (comma-separated on the file line)."""
    cleaned = []
    for value in values:
        item = value.strip()
        if not item:
            raise WriteError("Metadata values must not be empty.")
        if "\n" in item or "\r" in item:
            raise WriteError(f"Metadata value must be a single line: {value!r}")
        if "," in item:
            raise WriteError(
                "Metadata value must not contain commas (values are "
                f"comma-separated on the line): {item!r}"
            )
        if item.startswith(("@", "%")):
            raise WriteError(f"Metadata value must not start with '@' or '%': {item!r}")
        cleaned.append(item)
    return cleaned


def _clean_keyword(keyword: str) -> str:
    name = keyword.strip().lstrip("@").casefold()
    if not name:
        raise WriteError("'keyword' must not be empty.")
    if name == "tag":
        raise WriteError(
            "@tag cannot be edited here: a tag defines its heading's identity "
            "and must stay unique project-wide. Create, rename or move tags "
            "in novelWriter."
        )
    if name not in WRITE_KEYWORDS:
        allowed = ", ".join(f"@{key}" for key in WRITE_KEYWORDS)
        raise WriteError(
            f"Keyword '@{name}' is not editable here. Allowed keywords: {allowed}."
        )
    return name


# --- project/file preparation ------------------------------------------------------


def _prepare_write(config: Config, handle: str) -> tuple[Project, ProjectItem, Path]:
    """Resolve the target file with all pre-write guards in order."""
    project = Project(config.project_path)
    item = project.item(handle)  # validates handle + existence; version gate
    if is_project_locked(project.path):
        raise ProjectLockedError(project.path)
    doc_path = project.document_path(item.handle)
    if doc_path is None:
        raise WriteError(
            f"Document '{item.name}' ({item.handle}) has no file on disk; "
            "creating document files is not supported."
        )
    return project, item, doc_path


@dataclass(slots=True)
class _RawDoc:
    """The document file as raw text lines (endings kept), plus the number
    of lines the front-matter block occupies before ``body_lines[0]``."""

    text: str
    lines: list[str]
    fm_offset: int


def _read_raw(doc_path: Path) -> _RawDoc:
    """Read the file bytes exactly (BOM stripped for editing, kept on write)."""
    text = doc_path.read_bytes().decode("utf-8-sig")
    lines = text.splitlines(keepends=True)
    offset = 0
    if lines and lines[0].strip() == "+++":
        for end in range(1, len(lines)):
            if lines[end].strip() == "+++":
                offset = end + 1
                break
    return _RawDoc(text=text, lines=lines, fm_offset=offset)


# --- section selection -------------------------------------------------------------


def _pick_section(doc: ParsedDocument, item: ProjectItem, heading: str | None) -> int:
    """Choose the target heading section; refuse ambiguity on writes."""
    candidates = [i for i, section in enumerate(doc.sections) if section.heading is not None]
    if not candidates:
        raise WriteError(f"Document '{item.name}' has no heading sections; nothing to edit.")
    if heading is None:
        if len(candidates) == 1:
            return candidates[0]
        titles = [doc.sections[i].heading.title for i in candidates]
        raise WriteError(
            f"Document '{item.name}' has {len(candidates)} heading sections; "
            f"pass 'heading' to choose one. Headings: {titles}"
        )
    needle = heading.casefold()
    hits = [i for i in candidates if needle in doc.sections[i].heading.title.casefold()]  # type: ignore[union-attr]
    if not hits:
        titles = [doc.sections[i].heading.title for i in candidates]
        raise WriteError(f"No section matching '{heading}' in '{item.name}'. Headings: {titles}")
    if len(hits) > 1:
        titles = [doc.sections[i].heading.title for i in hits]
        raise WriteError(
            f"'{heading}' matches multiple sections in '{item.name}': {titles}. "
            "Use a more specific heading text."
        )
    return hits[0]


def _section_span(doc: ParsedDocument, index: int) -> tuple[int, int]:
    """Body-line span (start inclusive, end exclusive) of section ``index``."""
    start = doc.sections[index].start_line
    end = (
        doc.sections[index + 1].start_line
        if index + 1 < len(doc.sections)
        else len(doc.body_lines)
    )
    return start, end


def _span_lines(raw: _RawDoc, start: int, end: int) -> list[str]:
    return raw.lines[raw.fm_offset + start : raw.fm_offset + end]


# --- span builders (pure: span lines in, span lines out) ----------------------------


def _insert_after_keywords(span: list[str], line_text: str) -> list[str]:
    """Insert ``line_text`` after the last @keyword line that precedes any
    prose (novelWriter writes a blank line between the heading and its
    keyword block, so a contiguous scan from the heading would miss it)."""
    first_prose = next(
        (
            offset
            for offset in range(1, len(span))
            if not span[offset].startswith(("@", "%")) and span[offset].strip()
        ),
        len(span),
    )
    insert_at = 1
    for offset in range(1, first_prose):
        if KEYWORD_RE.match(span[offset]):
            insert_at = offset + 1
    if insert_at == 1 and len(span) > 1 and not span[1].strip():
        insert_at = 2  # keep the heading's trailing blank line in place
    anchor = span[insert_at - 1] if span else ""
    newline = _newline_of(anchor) if anchor else "\n"
    return [*span[:insert_at], f"{line_text}{newline}", *span[insert_at:]]


def _build_synopsis_span(span: list[str], cleaned: str) -> list[str]:
    """Replace the ``%Synopsis:`` line, or insert it into a prose-free section."""
    for offset, line in enumerate(span[1:], start=1):
        match = TYPED_COMMENT_RE.match(line)
        if (
            match is not None
            and match.group(2) is None
            and match.group(1).casefold() == "synopsis"
        ):
            new_line = f"{SYNOPSIS_PREFIX} {cleaned}{_line_ending(line)}"
            return [*span[:offset], new_line, *span[offset + 1 :]]
    prose = [line for line in span[1:] if not line.startswith(("@", "%")) and line.strip()]
    if prose:
        raise WriteError(
            f"The section has prose but no {SYNOPSIS_PREFIX} line; inserting one "
            "could misplace metadata. Add the line in novelWriter first, or "
            "target a section without prose."
        )
    return _insert_after_keywords(span, f"{SYNOPSIS_PREFIX} {cleaned}")


def _build_metadata_span(
    span: list[str], keyword: str, values: list[str], mode: str, item: ProjectItem
) -> list[str]:
    """Rewrite the section span with the ``@keyword`` change applied."""
    hits = []
    for offset, line in enumerate(span):
        if offset == 0:  # the heading line itself
            continue
        match = KEYWORD_RE.match(line)
        if match is not None and match.group(1).casefold() == keyword:
            hits.append(offset)

    if mode == "remove":
        if not hits:
            raise WriteError(
                f"No @{keyword} line in the target section of '{item.name}' to remove."
            )
        drop = set(hits)
        return [line for offset, line in enumerate(span) if offset not in drop]

    if mode == "add" and hits:
        last = hits[-1]
        match = KEYWORD_RE.match(span[last])
        existing = [v.strip() for v in (match.group(2) if match else "").split(",") if v.strip()]
        merged = existing + values
        new_line = f"@{keyword}: {', '.join(merged)}{_line_ending(span[last])}"
        return [*span[:last], new_line, *span[last + 1 :]]

    # replace (collapse duplicate lines to one), or create when absent
    line_value = f"@{keyword}: {', '.join(values)}"
    if hits:
        first = hits[0]
        drop = set(hits[1:])
        out = [line for offset, line in enumerate(span) if offset not in drop]
        out[first] = f"{line_value}{_line_ending(out[first])}"
        return out
    return _insert_after_keywords(span, line_value)


def _line_ending(line: str) -> str:
    """The line's own ending ('' when it is the EOF line without one)."""
    for ending in ("\r\n", "\n", "\r"):
        if line.endswith(ending):
            return ending
    return ""


def _newline_of(line: str) -> str:
    """A usable newline for a line inserted after ``line``."""
    ending = _line_ending(line)
    return ending if ending else "\n"


# --- commit: backup, atomic write, verify, restore -----------------------------------


def _commit(
    project: Project,
    item: ProjectItem,
    doc_path: Path,
    old_doc: ParsedDocument,
    old_index: int,
    raw: _RawDoc,
    start: int,
    end: int,
    new_span: list[str],
    expectation: Callable[[ParsedDocument, int], None],
    *,
    verify: Callable[[ParsedDocument], None] | None = None,
) -> dict[str, Any]:
    """Back up, write atomically, verify; restore from the backup on failure.

    ``verify`` replaces the default Phase 4 invariants for tools whose
    target section legitimately changes (append); it receives the
    re-parsed document.
    """
    backup = _backup_file(project.path, doc_path)
    start_raw = raw.fm_offset + start
    end_raw = raw.fm_offset + end
    prefix = "".join(raw.lines[:start_raw])
    suffix = "".join(raw.lines[end_raw:])
    new_text = prefix + "".join(new_span) + suffix

    _atomic_write(doc_path, new_text)
    try:
        new_doc = parse_document(doc_path, old_doc.handle)
        if verify is None:
            _verify_write(new_doc, old_doc, old_index, expectation)
        else:
            verify(new_doc)
    except NwMcpError as exc:
        _atomic_write_bytes(doc_path, backup.read_bytes())
        raise WriteError(
            f"Post-write verification failed for '{item.name}' ({exc}); the "
            f"file was restored from backup '{backup}'. Nothing was changed."
        ) from exc

    heading = old_doc.sections[old_index].heading
    assert heading is not None  # _pick_section only returns heading sections
    return {
        "handle": item.handle,
        "label": item.name,
        "section": {"level": heading.level, "title": heading.title, "marker": heading.marker},
        "backup": str(backup),
        "index_rebuilt": False,
        "note": INDEX_NOTE,
    }


def _verify_write(
    new_doc: ParsedDocument,
    old_doc: ParsedDocument,
    old_index: int,
    expectation: Callable[[ParsedDocument, int], None],
) -> None:
    """Structural invariants: front matter and every section's prose intact
    (the target section included — edits only touch @/% lines)."""
    if new_doc.front_matter != old_doc.front_matter:
        raise WriteError("Front matter changed unexpectedly.")
    if _prose_fingerprints(old_doc) != _prose_fingerprints(new_doc):
        raise WriteError("Prose changed unexpectedly (edits must touch only @/% lines).")
    new_index = _locate_target(new_doc, old_doc, old_index)
    expectation(new_doc, new_index)


def _locate_target(new_doc: ParsedDocument, old_doc: ParsedDocument, old_index: int) -> int:
    """Find the target section in the re-parsed document (heading + ordinal)."""
    heading = old_doc.sections[old_index].heading
    assert heading is not None
    key = (heading.level, heading.title, heading.marker)
    ordinal = sum(
        1
        for section in old_doc.sections[:old_index]
        if section.heading is not None
        and (section.heading.level, section.heading.title, section.heading.marker) == key
    )
    seen = 0
    for index, section in enumerate(new_doc.sections):
        if (
            section.heading is not None
            and (section.heading.level, section.heading.title, section.heading.marker) == key
        ):
            if seen == ordinal:
                return index
            seen += 1
    raise WriteError("Target section not found after write.")


def _prose_fingerprints(doc: ParsedDocument) -> list[tuple[str, ...]]:
    """Per-section prose lines (no heading/@/% lines), in section order."""
    fingerprints = []
    for index in range(len(doc.sections)):
        start, end = _section_span(doc, index)
        lines = doc.body_lines[start:end]
        fingerprints.append(tuple(line for line in lines[1:] if not line.startswith(("@", "%"))))
    return fingerprints


def _expect_synopsis(cleaned: str) -> Callable[[ParsedDocument, int], None]:
    def expect(new_doc: ParsedDocument, index: int) -> None:
        comments = new_doc.sections[index].comments
        texts = [
            comment.text
            for comment in comments
            if (comment.class_ or "").casefold() == "synopsis" and comment.key is None
        ]
        if cleaned not in texts:
            raise WriteError("The %Synopsis line is not present with the new text.")

    return expect


def _expect_metadata(
    keyword: str, expected: tuple[str, ...], mode: str
) -> Callable[[ParsedDocument, int], None]:
    def expect(new_doc: ParsedDocument, index: int) -> None:
        got = new_doc.sections[index].keywords.get(keyword, ())
        if mode == "remove":
            if got:
                raise WriteError(f"An @{keyword} line is still present after removal.")
        elif tuple(got) != expected:
            raise WriteError(
                f"The @{keyword} values after write are {list(got)}, expected {list(expected)}."
            )

    return expect


# --- file primitives -----------------------------------------------------------------


def _backup_file(project_path: Path, doc_path: Path) -> Path:
    """Copy the file to ``.mcp-backups/<timestamp>/`` inside the project."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backups = project_path / BACKUP_DIR_NAME
    target_dir = backups / stamp
    counter = 1
    while target_dir.exists():
        target_dir = backups / f"{stamp}-{counter:02d}"
        counter += 1
    target_dir.mkdir(parents=True, exist_ok=True)
    backup = target_dir / doc_path.name
    shutil.copy2(doc_path, backup)
    return backup


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write bytes atomically: temp file in the same folder, fsync, replace."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _atomic_write(path: Path, text: str) -> None:
    _atomic_write_bytes(path, text.encode("utf-8"))


def _error(message: str) -> dict[str, Any]:
    return {"error": message}


# --- Phase 5: structural writes (append / replace / create) --------------------------

# Layouts a created document may have (nwx ``layout`` attribute).
CREATE_LAYOUTS: tuple[str, ...] = ("DOCUMENT", "NOTE")

# All ``<item>`` elements sit flat inside ``<content>`` (hierarchy lives in
# the ``parent`` attributes), at one shared indent, one block per item.
ITEM_START_RE = re.compile(r'^([ \t]*)<item handle="([0-9a-fA-F]{13})"')
CONTENT_ITEMS_RE = re.compile(r'(<content\b[^>]*?\bitems=")(\d+)"')


def append_to_document(
    config: Config, handle: str, text: str, *, heading: str | None = None
) -> dict[str, Any]:
    """Append prose lines to one heading section (default: the last)."""
    if not config.allow_write:
        return _error(_WRITES_DISABLED)
    try:
        lines = _clean_prose_lines(text, what="text")
        project, item, doc_path = _prepare_write(config, handle)
        doc = parse_document(doc_path, item.handle)
        index = _pick_append_section(doc, item, heading)
        raw = _read_raw(doc_path)
        start, end = _section_span(doc, index)
        span = _span_lines(raw, start, end)
        anchor = span[-1] if span else ""
        if anchor and not _line_ending(anchor):
            raise WriteError(
                f"The last line of '{item.name}' has no newline; re-save the "
                "document in novelWriter once, then append."
            )
        newline = _newline_of(anchor) if anchor else "\n"
        block: list[str] = []
        if anchor.strip() and lines and lines[0].strip():
            block.append(newline)  # appended text starts its own paragraph
        block.extend(f"{line}{newline}" for line in lines)
        added_body = tuple(
            line[: -len(newline)] if line.endswith(newline) else line for line in block
        )
        new_span = [*span, *block]
        verify = _verify_append(doc, index, added_body)
        result = _commit(
            project, item, doc_path, doc, index, raw, start, end, new_span,
            _noop_expectation, verify=verify,
        )
        result["appended_lines"] = len(lines)
        return result
    except NwMcpError as exc:
        return _error(str(exc))


def replace_document_text(
    config: Config, handle: str, old_text: str, new_text: str
) -> dict[str, Any]:
    """Replace one exact, unique occurrence of ``old_text`` (prose only)."""
    if not config.allow_write:
        return _error(_WRITES_DISABLED)
    try:
        if not old_text.strip():
            raise WriteError("'old_text' must not be empty (exact-match replacement).")
        if old_text == new_text:
            raise WriteError("'old_text' and 'new_text' are identical; nothing to replace.")
        project, item, doc_path = _prepare_write(config, handle)
        doc = parse_document(doc_path, item.handle)
        raw = _read_raw(doc_path)
        body_start = sum(len(line) for line in raw.lines[: raw.fm_offset])
        body = raw.text[body_start:]
        first_body = raw.lines[raw.fm_offset] if raw.fm_offset < len(raw.lines) else ""
        ending = _newline_of(first_body) or "\n"

        match_text = old_text
        count = body.count(match_text)
        if count == 0 and "\n" in old_text and ending != "\n":
            match_text = old_text.replace("\n", ending)
            count = body.count(match_text)
        if count == 0:
            hint = (
                " (multi-line old_text must match the file's line endings)"
                if "\n" in old_text
                else ""
            )
            raise WriteError(f"old_text has no match in '{item.name}'{hint}.")
        if count > 1:
            raise WriteError(
                f"old_text matches {count} places in '{item.name}'; "
                "the match must be unique."
            )

        span_start = body_start + body.index(match_text)
        span_end = span_start + len(match_text)
        touched: list[int] = []
        offset = 0
        for pos, line in enumerate(raw.lines):
            line_end = offset + len(line)
            body_index = pos - raw.fm_offset
            if line_end > span_start and offset < span_end and line.strip():
                if line.startswith(("#", "@", "%")):
                    raise WriteError(
                        f"The match touches the {line.strip()[:40]!r} line. "
                        "Headings and @/% lines have dedicated tools (or "
                        "belong to novelWriter); replace prose only."
                    )
                section_index = _section_index_at(doc, body_index)
                if section_index is not None and section_index not in touched:
                    touched.append(section_index)
            offset = line_end
            if offset >= span_end:
                break
        touched_titles = [
            doc.sections[i].heading.title if doc.sections[i].heading is not None
            else "(before the first heading)"
            for i in touched
        ]

        new_ending_text = new_text.replace("\n", ending) if ending != "\n" else new_text
        for line in new_ending_text.split(ending):
            if HEADING_RE.match(line) or KEYWORD_RE.match(line) or line.startswith("%"):
                raise WriteError(
                    f"new_text introduces a heading/@keyword/%comment line "
                    f"({line!r}); those have dedicated tools (or belong to "
                    "novelWriter)."
                )

        new_text_full = raw.text[:body_start] + body.replace(match_text, new_ending_text, 1)
        verify = _verify_replace(doc, touched, match_text, new_ending_text)
        backup = _backup_file(project.path, doc_path)
        _atomic_write_bytes(doc_path, new_text_full.encode("utf-8"))
        try:
            verify(parse_document(doc_path, item.handle))
        except NwMcpError as exc:
            _atomic_write_bytes(doc_path, backup.read_bytes())
            raise WriteError(
                f"Post-write verification failed for '{item.name}' ({exc}); the "
                f"file was restored from backup '{backup}'. Nothing was changed."
            ) from exc
        return {
            "handle": item.handle,
            "label": item.name,
            "sections": touched_titles,
            "backup": str(backup),
            "index_rebuilt": False,
            "note": INDEX_NOTE,
        }
    except NwMcpError as exc:
        return _error(str(exc))


def create_document(
    config: Config, parent: str, label: str, layout: str = "DOCUMENT", text: str = ""
) -> dict[str, Any]:
    """Create a document under ``parent``: new .md file + nwx tree entry."""
    if not config.allow_write:
        return _error(_WRITES_DISABLED)
    try:
        clean_layout = layout.strip().upper() if isinstance(layout, str) else ""
        if clean_layout not in CREATE_LAYOUTS:
            raise WriteError(
                f"layout must be one of {list(CREATE_LAYOUTS)}, got {layout!r}."
            )
        clean_label = label.strip() if isinstance(label, str) else ""
        if not clean_label:
            raise WriteError("'label' must not be empty.")
        if "\n" in clean_label or "\r" in clean_label:
            raise WriteError("'label' must be a single line.")
        if '"' in clean_label or "\\" in clean_label:
            raise WriteError(
                "'label' must not contain quotes or backslashes: the document "
                "front matter cannot represent them safely."
            )
        if any(ord(char) < 32 for char in clean_label):
            raise WriteError("'label' must not contain control characters.")
        prose_lines = _clean_prose_lines(text, what="text") if text.strip() else []

        project = Project(config.project_path)  # version gate / project check
        parent_item = project.item(parent)  # validates handle + existence
        if is_project_locked(project.path):
            raise ProjectLockedError(project.path)
        if parent_item.item_class == "TRASH":
            raise WriteError(
                "Refusing to create a document inside Trash; restore or move "
                "items in novelWriter instead."
            )

        nwx_path = project.path / PROJECT_FILE_NAME
        old_items = project.items()
        taken = {it.handle for it in old_items}
        content_dir = project.path / CONTENT_DIR_NAME
        for extension in DOC_FILE_EXTENSIONS:
            taken.update(path.stem for path in content_dir.glob(f"*{extension}"))
        new_handle = secrets.token_hex(7)[:13]
        while new_handle in taken:
            new_handle = secrets.token_hex(7)[:13]

        item_class = parent_item.item_class
        root_attr = parent_item.root or parent_item.handle
        siblings = [it for it in old_items if it.parent == parent_item.handle]
        order = max((s.order for s in siblings if s.order is not None), default=-1) + 1
        level = _derive_heading_level(project, parent_item)

        nwx_lines = nwx_path.read_bytes().decode("utf-8").splitlines(keepends=True)
        starts: dict[str, int] = {}
        ends: dict[str, int] = {}
        indents: dict[str, tuple[str, str]] = {}
        for pos, line in enumerate(nwx_lines):
            match = ITEM_START_RE.match(line)
            if match is not None:
                starts[match.group(2)] = pos
                indents[match.group(2)] = (match.group(1), _child_indent(nwx_lines, pos))
        for pos, line in enumerate(nwx_lines):
            if line.strip() == "</item>":
                for item_handle, start in starts.items():
                    if start < pos and item_handle not in ends:
                        ends[item_handle] = pos
        if parent_item.handle not in starts or parent_item.handle not in ends:
            raise WriteError(
                "nwProject.nwx does not use the expected one-block-per-item "
                "layout; refusing to edit it."
            )

        anchor = _insertion_anchor(old_items, parent_item.handle, ends)
        insert_at = ends[anchor] + 1
        insert_pos = next(
            i for i, it in enumerate(old_items) if it.handle == anchor
        ) + 1
        newline = _line_ending(nwx_lines[starts[parent_item.handle]]) or "\n"
        item_indent, child_indent = indents[parent_item.handle]
        status_attr = f' status="{parent_item.status}"' if parent_item.status else ""
        import_attr = f' import="{parent_item.importance}"' if parent_item.importance else ""
        block = [
            f'{item_indent}<item handle="{new_handle}" parent="{parent_item.handle}" '
            f'root="{root_attr}" order="{order}" type="FILE" class="{item_class}" '
            f'layout="{clean_layout}">{newline}',
            f'{child_indent}<meta expanded="yes" />{newline}',
            f'{child_indent}<name{status_attr}{import_attr} active="yes">'
            f"{xml_escape(clean_label)}</name>{newline}",
            f"{item_indent}</item>{newline}",
        ]
        new_nwx_text = (
            "".join(nwx_lines[:insert_at]) + "".join(block) + "".join(nwx_lines[insert_at:])
        )
        count_match = CONTENT_ITEMS_RE.search(new_nwx_text)
        if count_match is not None:
            new_nwx_text = (
                new_nwx_text[: count_match.start(2)]
                + str(int(count_match.group(2)) + 1)
                + new_nwx_text[count_match.end(2) :]
            )

        created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        heading_line = f"{'#' * level} {clean_label}"
        body = heading_line + "\n\n"
        if prose_lines:
            body += "\n".join(prose_lines) + "\n"
        md_text = (
            "+++\n"
            f'name = "{clean_label}"\n'
            f'parent = "{parent_item.handle}"\n'
            f'handle = "{new_handle}"\n'
            f'class = "{item_class}"\n'
            f'layout = "{clean_layout}"\n'
            f'textHash = "{hashlib.sha1(body.encode("utf-8")).hexdigest()}"\n'
            f'createdDate = "{created}"\n'
            f'updatedDate = "{created}"\n'
            f"+++\n{body}"
        )

        new_item = ProjectItem(
            handle=new_handle,
            parent=parent_item.handle,
            root=root_attr,
            order=order,
            item_type="FILE",
            item_class=item_class,
            layout=clean_layout,
            name=clean_label,
            status=parent_item.status,
            importance=parent_item.importance,
            active=True,
            meta=ItemMeta(expanded=True),  # matches the written <meta expanded="yes" />
        )
        backup = _backup_file(project.path, nwx_path)
        md_path = content_dir / f"{new_handle}.md"
        _atomic_write_bytes(md_path, md_text.encode("utf-8"))
        try:
            _atomic_write_bytes(nwx_path, new_nwx_text.encode("utf-8"))
            _verify_create(
                nwx_path, md_path, old_items, insert_pos, new_item,
                clean_label, level, prose_lines,
            )()
        except NwMcpError as exc:
            _atomic_write_bytes(nwx_path, backup.read_bytes())
            md_path.unlink(missing_ok=True)
            raise WriteError(
                f"Post-write verification failed ({exc}); nwProject.nwx was "
                f"restored from backup '{backup}' and the new document file "
                "was removed. Nothing was changed."
            ) from exc
        return {
            "handle": new_handle,
            "label": clean_label,
            "parent": {"handle": parent_item.handle, "label": parent_item.name},
            "class": item_class,
            "layout": clean_layout,
            "heading": {"level": level, "title": clean_label, "marker": False},
            "file": str(md_path),
            "backup": str(backup),
            "index_rebuilt": False,
            "note": INDEX_NOTE,
        }
    except NwMcpError as exc:
        return _error(str(exc))


# --- Phase 5 helpers -----------------------------------------------------------------


_WRITES_DISABLED = (
    "Writes are disabled: start the server with NW_MCP_ALLOW_WRITE=1 "
    "to enable them."
)


def _clean_prose_lines(text: str, *, what: str) -> list[str]:
    """Prose-only multi-line payload as lines without endings.

    Line structure is kept verbatim (blank interior lines are paragraph
    separators); outer whitespace is stripped. Headings, @keywords and
    %comments are refused: they change outline/index semantics and belong
    to the dedicated tools or novelWriter itself.
    """
    cleaned = text.strip()
    if not cleaned:
        raise WriteError(f"'{what}' must not be empty.")
    normalized = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    for line in lines:
        if (
            HEADING_RE.match(line)
            or KEYWORD_RE.match(line)
            or TYPED_COMMENT_RE.match(line)
            or line.startswith("%")
        ):
            raise WriteError(
                f"{what} must be prose only; the line {line!r} looks like a "
                "heading, @keyword or %comment line. Headings and metadata "
                "have dedicated tools (or belong to novelWriter)."
            )
    return lines


def _pick_append_section(doc: ParsedDocument, item: ProjectItem, heading: str | None) -> int:
    """Target section for appends: given selector, else the last section."""
    candidates = [i for i, section in enumerate(doc.sections) if section.heading is not None]
    if not candidates:
        raise WriteError(f"Document '{item.name}' has no heading sections; nothing to append to.")
    if heading is None:
        return candidates[-1]
    return _pick_section(doc, item, heading)


def _noop_expectation(new_doc: ParsedDocument, index: int) -> None:
    """Placeholder for tools that carry their own verifier."""


def _heading_signature(doc: ParsedDocument) -> tuple[tuple[int, str, bool] | None, ...]:
    return tuple(
        section.heading
        and (section.heading.level, section.heading.title, section.heading.marker)
        for section in doc.sections
    )


def _metadata_signature(doc: ParsedDocument) -> tuple[tuple[dict, tuple], ...]:
    return tuple(
        (dict(section.keywords), tuple((c.text, c.class_, c.key) for c in section.comments))
        for section in doc.sections
    )


def _section_index_at(doc: ParsedDocument, body_index: int) -> int | None:
    """Index of the section owning body line ``body_index`` (None if outside)."""
    for index in range(len(doc.sections)):
        start, end = _section_span(doc, index)
        if start <= body_index < end:
            return index
    return None


def _verify_append(
    old_doc: ParsedDocument, index: int, added: tuple[str, ...]
) -> Callable[[ParsedDocument], None]:
    """Append invariants: structure frozen, target section grows by exactly
    ``added`` at its end, every other section byte-faithful."""
    old_heads = _heading_signature(old_doc)
    old_fp = _prose_fingerprints(old_doc)

    def verify(new_doc: ParsedDocument) -> None:
        if new_doc.front_matter != old_doc.front_matter:
            raise WriteError("Front matter changed unexpectedly.")
        if _heading_signature(new_doc) != old_heads:
            raise WriteError("Heading structure changed unexpectedly.")
        new_fp = _prose_fingerprints(new_doc)
        if len(new_fp) != len(old_fp):
            raise WriteError("Section structure changed unexpectedly.")
        for pos, (before, after) in enumerate(zip(old_fp, new_fp, strict=False)):
            expected = before + added if pos == index else before
            if after != expected:
                raise WriteError(
                    "Prose changed outside the appended block."
                    if pos != index
                    else "The appended text is not at the end of the target section."
                )

    return verify


def _verify_replace(
    old_doc: ParsedDocument,
    touched: list[int],
    match_text: str,
    new_text_e: str,
) -> Callable[[ParsedDocument], None]:
    """Replace invariants: metadata and structure frozen; the only prose
    change is the substitution, in the section(s) the match touched."""
    old_heads = _heading_signature(old_doc)
    old_meta = _metadata_signature(old_doc)

    def verify(new_doc: ParsedDocument) -> None:
        if new_doc.front_matter != old_doc.front_matter:
            raise WriteError("Front matter changed unexpectedly.")
        if _heading_signature(new_doc) != old_heads:
            raise WriteError("Heading structure changed unexpectedly.")
        if _metadata_signature(new_doc) != old_meta:
            raise WriteError("A @keyword or %comment line changed unexpectedly.")
        old_joined = _joined_prose(old_doc)
        new_joined = _joined_prose(new_doc)
        for pos, (before, after) in enumerate(zip(old_joined, new_joined, strict=False)):
            if pos in touched:
                match_lf = match_text.replace("\r\n", "\n").replace("\r", "\n")
                expected = before.replace(match_lf, new_text_e.replace("\r\n", "\n"), 1)
            else:
                expected = before
            if after != expected:
                raise WriteError("Prose changed outside the replaced text.")

    return verify


def _joined_prose(doc: ParsedDocument) -> list[str]:
    """Each section's prose fingerprint joined with newlines, so a match
    that spans lines compares as one string."""
    return ["\n".join(lines) for lines in _prose_fingerprints(doc)]


def _insertion_anchor(
    items: tuple[ProjectItem, ...], parent_handle: str, ends: dict[str, int]
) -> str:
    """The item block after which the new child's block is inserted: the
    parent's last descendant in physical order, else the parent itself."""
    children_map: dict[str, list[str]] = {}
    for item in items:
        if item.parent is not None:
            children_map.setdefault(item.parent, []).append(item.handle)
    subtree: set[str] = set()
    stack = [parent_handle]
    while stack:
        current = stack.pop()
        for child in children_map.get(current, []):
            if child not in subtree:
                subtree.add(child)
                stack.append(child)
    for item in reversed(items):
        if item.handle in subtree and item.handle in ends:
            return item.handle
    return parent_handle


def _child_indent(nwx_lines: list[str], item_start: int) -> str:
    """The indent of the ``<meta>``/``<name>`` lines inside an item block."""
    for line in nwx_lines[item_start + 1 :]:
        stripped = line.strip()
        if stripped == "</item>":
            break
        if stripped.startswith(("<meta", "<name")):
            return line[: len(line) - len(line.lstrip())]
    return ""


def _derive_heading_level(project: Project, parent_item: ProjectItem) -> int:
    """Heading level of a created document: one below a FILE parent's own
    level (chapter ## -> scene ###), else H1."""
    if parent_item.item_type != "FILE":
        return 1
    meta_heading = parent_item.meta.heading if parent_item.meta is not None else None
    if meta_heading in ("H1", "H2", "H3", "H4"):
        return min(int(meta_heading[1]) + 1, 4)
    for section in project.document(parent_item.handle).sections:
        if section.heading is not None:
            return min(section.heading.level + 1, 4)
    return 1


def _verify_create(
    nwx_path: Path,
    md_path: Path,
    old_items: tuple[ProjectItem, ...],
    insert_pos: int,
    new_item: ProjectItem,
    label: str,
    level: int,
    prose_lines: list[str],
) -> Callable[[], None]:
    """Create invariants: tree = old items plus the new one at the insertion
    point; the new document parses with the expected front matter, heading
    and initial prose."""

    def verify() -> None:
        parsed = parse_project_file(nwx_path)
        expected = (*old_items[:insert_pos], new_item, *old_items[insert_pos:])
        if parsed.items != expected:
            raise WriteError(
                "The project tree after creation does not match the expected items."
            )
        doc = parse_document(md_path, new_item.handle)
        front_matter = doc.front_matter
        if (
            front_matter is None
            or front_matter.handle != new_item.handle
            or front_matter.name != label
        ):
            raise WriteError("The new document's front matter is incomplete.")
        expected_body = (f"{'#' * level} {label}", "", *prose_lines)
        if doc.body_lines != expected_body:
            raise WriteError("The new document's body is not the expected heading + prose.")

    return verify

