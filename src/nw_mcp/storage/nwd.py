"""Clean-room parser for novelWriter documents, ``content/*.nwd`` (Phase 1).

Built from the published File Format Spec only (project plan, section 3).

A ``.nwd`` file is plain text with three kinds of lines:

- ``%`` lines: headings and metadata blocks (``%Chapter:``, ``%Scene:``,
  ``%Section:``, ``%Synopsis:``, ``%Comment:`` ...),
- ``@`` lines: metadata keywords (``@pov:``, ``@char:``, ``@location:``,
  ``@plot:`` ...), which may continue on indented lines,
- body text: everything else.

Responsibilities: split a document into headings, collect metadata
keywords, synopsis and comment lines, and keep the body text available
with its original line structure for pagination.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class NwdHeading:
    """One heading line in a document (draft model)."""

    level: int
    title: str


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """Draft model of a parsed ``.nwd`` document (Phase 1 finalizes fields)."""

    handle: str
    headings: tuple[NwdHeading, ...]
    keywords: dict[str, tuple[str, ...]]
    synopsis: str | None


def parse_document(path: Path, handle: str) -> ParsedDocument:
    """Parse a single ``.nwd`` document (Phase 1)."""
    raise NotImplementedError("Document parsing lands in Phase 1.")
