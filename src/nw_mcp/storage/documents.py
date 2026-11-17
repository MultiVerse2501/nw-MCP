"""Clean-room parser for novelWriter documents, ``content/*.md`` (Phase 1).

Built from the published documentation and black-box observation of real
project files only (see staged-plan/source-of-truth-map.md); no novelWriter
source code is read, imported, or copied. Historical releases stored
documents as ``content/*.nwd``; current releases (format 1.6, app 26.2.3)
use ``.md`` — both extensions are accepted when resolving a handle.

A document file is UTF-8 plain text with:

- an optional TOML-style front-matter block delimited by ``+++`` lines
  (``name``, ``parent``, ``handle``, ``class``, ``layout``, ``textHash``,
  ``createdDate``, ``updatedDate``),
- heading lines ``#`` .. ``####`` (optionally with a ``!`` marker:
  ``#!`` title, ``##!`` unnumbered chapter, ``###!`` hard scene break;
  the space after ``#``/``!`` is mandatory),
- ``@keyword: value, ...`` metadata lines, which belong to the heading
  section they appear in (not the document as a whole),
- ``%Comment:`` / ``%Class.Key:`` comment lines (``%Synopsis:``,
  ``%Short:``, ``%Story.x:``, ``%Note.x:``, ``%Footnote.id:`` ...),
- body text lines.

Structure is inferred from headings: a document is split into sections at
every heading line; each :class:`Section` owns the keywords, comments and
body text until the next heading of any level.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

HEADING_RE = re.compile(r"^(#{1,4})(!?)\s+(.*)$")
KEYWORD_RE = re.compile(r"^@([A-Za-z]+):\s*(.*)$")
TYPED_COMMENT_RE = re.compile(r"^%([A-Za-z]+)(?:\.([A-Za-z0-9]+))?:\s*(.*)$")
FRONT_MATTER_RE = re.compile(r"^([A-Za-z]+)\s*=\s*(.*)$")
FRONT_MATTER_FENCE = "+++"


@dataclass(frozen=True, slots=True)
class FrontMatter:
    """The ``+++`` TOML-style block at the top of a document (optional)."""

    name: str | None = None
    parent: str | None = None
    handle: str | None = None
    item_class: str | None = None
    layout: str | None = None
    text_hash: str | None = None
    created_date: str | None = None
    updated_date: str | None = None


@dataclass(frozen=True, slots=True)
class Heading:
    """One heading line in a document."""

    level: int  # 1..4: partition, chapter, scene, section
    title: str
    marker: bool = False  # a '!' variant (#!, ##!, ###!)


@dataclass(frozen=True, slots=True)
class Comment:
    """One ``%`` comment line: plain, ``%Class:``, or ``%Class.Key:``."""

    text: str
    class_: str | None = None
    key: str | None = None


@dataclass(frozen=True, slots=True)
class Section:
    """One heading and the keyword/comment/body lines that follow it."""

    heading: Heading | None  # None = content before the first heading
    keywords: dict[str, tuple[str, ...]] = field(default_factory=dict)
    comments: tuple[Comment, ...] = ()
    start_line: int = 0  # 0-based index into ParsedDocument.body_lines


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """Parsed content document (finalized Phase 0 model)."""

    handle: str
    front_matter: FrontMatter | None
    sections: tuple[Section, ...]
    body_lines: tuple[str, ...]  # text minus front matter, for pagination


def parse_document(path: Path, handle: str) -> ParsedDocument:
    """Parse a single content document."""
    raw = path.read_text(encoding="utf-8-sig")
    lines = raw.splitlines()

    front_matter, body_lines = _split_front_matter(lines)
    return ParsedDocument(
        handle=handle,
        front_matter=front_matter,
        sections=_split_sections(body_lines),
        body_lines=tuple(body_lines),
    )


def section_body_lines(doc: ParsedDocument, index: int) -> list[str]:
    """Body lines of section ``index``, up to (excluding) the next heading.

    Includes the heading line itself, keyword lines and comment lines.
    """
    if index < 0 or index >= len(doc.sections):
        raise IndexError(f"section index {index} out of range (0..{len(doc.sections) - 1})")
    start = doc.sections[index].start_line
    end = (
        doc.sections[index + 1].start_line if index + 1 < len(doc.sections) else len(doc.body_lines)
    )
    return list(doc.body_lines[start:end])


def section_text(doc: ParsedDocument, index: int) -> str:
    """The faithful file content of section ``index`` (heading through end)."""
    return "\n".join(section_body_lines(doc, index))


def count_words(lines: Iterable[str]) -> tuple[int, int]:
    """Word and character counts for the given lines, excluding metadata.

    Lines starting with ``@`` (keywords) and ``%`` (comments) are not part
    of the prose and are excluded from both counts. The character count is
    whitespace-collapsed (report metric, not a byte count).
    """
    prose = "\n".join(line for line in lines if not line.startswith(("@", "%")))
    collapsed = " ".join(prose.split())
    return len(prose.split()), len(collapsed)


def _split_front_matter(lines: list[str]) -> tuple[FrontMatter | None, list[str]]:
    """Split off the ``+++`` fenced block, if present and well-formed."""
    if not lines or lines[0].strip() != FRONT_MATTER_FENCE:
        return None, lines

    for end in range(1, len(lines)):
        if lines[end].strip() == FRONT_MATTER_FENCE:
            return _parse_front_matter(lines[1:end]), lines[end + 1 :]
    return None, lines  # unterminated fence: treat whole file as body


def _parse_front_matter(block: list[str]) -> FrontMatter:
    fields: dict[str, str] = {}
    for line in block:
        match = FRONT_MATTER_RE.match(line.strip())
        if not match:
            continue
        key, raw_value = match.group(1).lower(), match.group(2).strip()
        if len(raw_value) >= 2 and raw_value.startswith('"') and raw_value.endswith('"'):
            raw_value = raw_value[1:-1]
        fields[key] = raw_value

    return FrontMatter(
        name=fields.get("name"),
        parent=fields.get("parent"),
        handle=fields.get("handle"),
        item_class=fields.get("class"),
        layout=fields.get("layout"),
        text_hash=fields.get("texthash"),
        created_date=fields.get("createddate"),
        updated_date=fields.get("updateddate"),
    )


def _split_sections(body_lines: list[str]) -> tuple[Section, ...]:
    """Split body text into sections at every heading line."""
    sections: list[Section] = []
    current = Section(heading=None, start_line=0)
    started = False  # True once the current section has any content

    for index, line in enumerate(body_lines):
        heading_match = HEADING_RE.match(line)
        if heading_match:
            if started:
                sections.append(current)
            current = Section(
                heading=Heading(
                    level=len(heading_match.group(1)),
                    title=heading_match.group(3).strip(),
                    marker=heading_match.group(2) == "!",
                ),
                start_line=index,
            )
            started = True
            continue

        keyword_match = KEYWORD_RE.match(line)
        if keyword_match:
            values = tuple(
                value.strip() for value in keyword_match.group(2).split(",") if value.strip()
            )
            if values:
                key = keyword_match.group(1).lower()
                merged = (*current.keywords.get(key, ()), *values)
                keywords = {**current.keywords, key: merged}
                current = Section(
                    heading=current.heading,
                    keywords=keywords,
                    comments=current.comments,
                    start_line=current.start_line,
                )
                started = True
            continue

        typed_match = TYPED_COMMENT_RE.match(line)
        if typed_match or line.startswith("%"):
            if typed_match:
                comment = Comment(
                    text=typed_match.group(3).strip(),
                    class_=typed_match.group(1) or None,
                    key=typed_match.group(2),
                )
            else:
                comment = Comment(text=line[1:].strip())
            current = Section(
                heading=current.heading,
                keywords=current.keywords,
                comments=(*current.comments, comment),
                start_line=current.start_line,
            )
            started = True
            continue

        started = True  # body text line

    if started:
        sections.append(current)
    return tuple(sections)
