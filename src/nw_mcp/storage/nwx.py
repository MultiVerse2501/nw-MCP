"""Clean-room parser for ``nwProject.nwx`` (Phase 1).

Built from the published File Format Spec (staged-plan/reference/) and
black-box observation of real project files only; no novelWriter source
code is read, imported, or copied (project plan, section 3). The spec
PDF covers format 1.5; the 1.6 deltas (indexRevision, projectTarget/
dailyTarget/targetSkipRoots settings) are recorded in
staged-plan/source-of-truth-map.md and modeled below.

Responsibilities:

- Validate the XML structure and the ``fileVersion`` attribute against
  ``constants.SUPPORTED_FILE_VERSIONS`` (unknown versions are refused).
- Parse project metadata, label tables (status/importance), targets, and
  the item tree.
- Item order is the physical order inside ``<content>``; the ``order``
  attribute is a debug hint only.
- Parsing is hardened (defusedxml or equivalent) against malformed or
  malicious XML (SECURITY.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ProjectMeta:
    """Project-level metadata from the root and ``<project>`` nodes."""

    file_version: str
    file_revision: int | None = None
    app_version: str | None = None
    hex_version: str | None = None
    timestamp: str | None = None
    project_id: str | None = None
    name: str | None = None
    author: str | None = None
    save_count: int | None = None
    auto_count: int | None = None
    edit_time: int | None = None
    index_revision: int | None = None  # 1.6 addition, not in the spec


@dataclass(frozen=True, slots=True)
class LabelEntry:
    """One status or importance label from ``<settings>``."""

    key: str  # "s123abc" / "i123abc"
    label: str
    count: int | None = None
    color: str | None = None
    shape: str | None = None


@dataclass(frozen=True, slots=True)
class ItemMeta:
    """Indexer-collected per-item data (advisory; rebuilt by the app)."""

    expanded: bool | None = None
    heading: str | None = None  # "H0".."H4" — first heading of the document
    char_count: int | None = None
    word_count: int | None = None
    para_count: int | None = None
    cursor_pos: int | None = None


@dataclass(frozen=True, slots=True)
class ProjectItem:
    """One entry in the project tree.

    Field names mirror the XML attributes, except that ``class`` and
    ``type`` (Python keywords) are renamed. ``parent`` is None only for
    ROOT items; ``layout`` applies to FILE items only.
    """

    handle: str
    parent: str | None
    root: str | None
    order: int | None
    item_type: str  # ROOT | FOLDER | FILE
    item_class: str  # NOVEL PLOT CHARACTER WORLD TIMELINE OBJECT ENTITY
    # CUSTOM ARCHIVE TRASH TEMPLATE
    layout: str | None  # DOCUMENT | NOTE
    name: str
    status: str | None = None  # <name status="...">
    importance: str | None = None  # <name import="...">
    active: bool | None = None
    meta: ItemMeta | None = None


@dataclass(frozen=True, slots=True)
class ParsedProject:
    """Parsed project file (finalized Phase 0 model)."""

    meta: ProjectMeta
    items: tuple[ProjectItem, ...]  # physical order
    status_labels: tuple[LabelEntry, ...] = ()
    importance_labels: tuple[LabelEntry, ...] = ()
    auto_replace: dict[str, str] = field(default_factory=dict)
    project_target: int | None = None
    project_target_mode: str | None = None
    daily_target: int | None = None
    target_skip_roots: tuple[str, ...] = ()
    novel_words: int | None = None
    notes_words: int | None = None
    novel_chars: int | None = None
    notes_chars: int | None = None


def parse_project_file(path: Path) -> ParsedProject:
    """Parse ``nwProject.nwx`` into a :class:`ParsedProject` (Phase 1)."""
    raise NotImplementedError("Project file parsing lands in Phase 1.")
