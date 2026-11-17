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

from dataclasses import dataclass, field
from pathlib import Path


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
    """Parse a single content document (Phase 1)."""
    raise NotImplementedError("Document parsing lands in Phase 1.")
