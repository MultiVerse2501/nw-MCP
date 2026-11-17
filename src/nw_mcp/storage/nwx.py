"""Clean-room parser for ``nwProject.nwx`` (Phase 1).

Built from the published File Format Spec only; no novelWriter source code
is read, imported, or copied (project plan, section 3). The dataclasses
below are a draft model, to be finalized in Phase 1.

Responsibilities:

- Validate the XML structure and the ``fileVersion`` attribute against
  ``constants.SUPPORTED_FILE_VERSIONS`` (unknown versions are refused).
- Parse project metadata: title, author, word/char counts, status labels.
- Parse the item tree: handle, parent, root, order, type, class, layout,
  name and status for every item.

Parsing is hardened (defusedxml or equivalent) against malformed or
malicious XML (SECURITY.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ProjectItem:
    """One entry in the project tree (draft model).

    Field names mirror the XML attributes of an ``<item>`` element, except
    that ``class`` and ``type`` (Python keywords) are renamed.
    """

    handle: str
    parent: str | None
    root: str | None
    order: int
    item_type: str
    item_class: str
    layout: str
    name: str
    status: str | None = None


@dataclass(frozen=True, slots=True)
class ParsedProject:
    """Draft model of a parsed project file (Phase 1 finalizes fields)."""

    file_version: str
    title: str | None
    author: str | None
    items: tuple[ProjectItem, ...]


def parse_project_file(path: Path) -> ParsedProject:
    """Parse ``nwProject.nwx`` into a :class:`ParsedProject` (Phase 1)."""
    raise NotImplementedError("Project file parsing lands in Phase 1.")
