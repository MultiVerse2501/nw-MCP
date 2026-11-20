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

import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from nw_mcp.config import Config
from nw_mcp.constants import BACKUP_DIR_NAME
from nw_mcp.errors import NwMcpError, ProjectLockedError, WriteError
from nw_mcp.storage.documents import (
    KEYWORD_RE,
    TYPED_COMMENT_RE,
    ParsedDocument,
    parse_document,
)
from nw_mcp.storage.lockfile import is_project_locked
from nw_mcp.storage.nwx import ProjectItem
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
) -> dict[str, Any]:
    """Back up, write atomically, verify; restore from the backup on failure."""
    backup = _backup_file(project.path, doc_path)
    start_raw = raw.fm_offset + start
    end_raw = raw.fm_offset + end
    prefix = "".join(raw.lines[:start_raw])
    suffix = "".join(raw.lines[end_raw:])
    new_text = prefix + "".join(new_span) + suffix

    _atomic_write(doc_path, new_text)
    try:
        new_doc = parse_document(doc_path, old_doc.handle)
        _verify_write(new_doc, old_doc, old_index, expectation)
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
