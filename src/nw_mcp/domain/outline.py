"""Novel outline construction (Phase 1).

Builds the novel outline -- partition, chapter, scene and section entries
in project order, with synopses and metadata -- from the parsed project.

Structure is inferred from headings (see usage docs): the outline walks
NOVEL-class roots in physical tree order and emits one entry per heading
section of every FILE item with layout DOCUMENT. Notes are excluded; Trash
is always excluded; Archive is included only when asked (plan: Trash and
Archive left out by default, ``NW_MCP_INCLUDE_ARCHIVE=1`` covers Archive).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from nw_mcp.storage.documents import (
    Comment,
    ParsedDocument,
    count_words,
    section_body_lines,
)
from nw_mcp.storage.project import Project

SYNOPSIS_CLASSES = ("Synopsis", "Short")


@dataclass(frozen=True, slots=True)
class OutlineEntry:
    """One heading entry of the novel outline."""

    handle: str  # owning document handle
    label: str  # document label (tree name)
    root_handle: str
    root_label: str
    level: int  # 1..4: partition, chapter, scene, section
    title: str
    marker: bool  # heading had a '!' variant
    keywords: dict[str, tuple[str, ...]] = field(default_factory=dict)
    synopsis: str | None = None
    word_count: int = 0
    char_count: int = 0
    start_line: int = 0  # within the document body
    section_index: int = 0  # index into ParsedDocument.sections (internal; not serialized)


def build_outline(project: Project, *, include_archive: bool = False) -> list[OutlineEntry]:
    """Return outline entries in project order."""
    roots = [
        item
        for item in project.items()
        if item.item_type == "ROOT"
        and (item.item_class == "NOVEL" or (include_archive and item.item_class == "ARCHIVE"))
    ]

    entries: list[OutlineEntry] = []
    for root in roots:
        for item in _walk(project, root.handle):
            if item.item_type != "FILE" or item.layout != "DOCUMENT":
                continue
            doc = project.document(item.handle)
            for index, section in enumerate(doc.sections):
                if section.heading is None:
                    continue  # text before the first heading is not outline
                entries.append(_entry(item.handle, item.name, root.handle, root.name, doc, index))

    return entries


def _walk(project: Project, handle: str):
    """Yield descendants of ``handle`` depth-first, in physical order."""
    for child in project.children(handle):
        yield child
        yield from _walk(project, child.handle)


def _entry(
    handle: str,
    label: str,
    root_handle: str,
    root_label: str,
    doc: ParsedDocument,
    index: int,
) -> OutlineEntry:
    section = doc.sections[index]
    heading = section.heading
    assert heading is not None  # callers skip heading-less sections

    body = section_body_lines(doc, index)
    if body and doc.sections[index].heading is not None:
        body = body[1:]  # exclude the heading line from prose counts
    words, chars = count_words(body)

    return OutlineEntry(
        handle=handle,
        label=label,
        root_handle=root_handle,
        root_label=root_label,
        level=heading.level,
        title=heading.title,
        marker=heading.marker,
        keywords=dict(section.keywords),
        synopsis=_synopsis(section.comments),
        word_count=words,
        char_count=chars,
        start_line=section.start_line,
        section_index=index,
    )


def _synopsis(comments: tuple[Comment, ...]) -> str | None:
    for wanted in SYNOPSIS_CLASSES:
        for comment in comments:
            if comment.class_ == wanted:
                return comment.text
    return None
