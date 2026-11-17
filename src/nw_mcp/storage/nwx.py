"""Clean-room parser for ``nwProject.nwx`` (Phase 1).

Built from the published File Format Spec (staged-plan/reference/) and
black-box observation of real project files only; no novelWriter source
code is read, imported, or copied (project plan, section 3). The spec
PDF covers format 1.5; the 1.6 deltas (indexRevision, projectTarget/
dailyTarget/targetSkipRoots settings) are recorded in
staged-plan/source-of-truth-map.md and parsed below.

Parsing rules (phase-0-research.md):

- The ``fileVersion`` attribute gates everything else; unknown versions
  are refused (:class:`~nw_mcp.errors.UnsupportedVersionError`).
- Item order is the physical order inside ``<content>``; the ``order``
  attribute is a debug hint only.
- Tolerate absence: optional nodes/attributes get typed defaults; a
  missing ``root`` attribute is computed from the parent chain, and a
  missing ``class`` attribute is inherited from the nearest ancestor.
- Handles are validated as 13-character hex strings.
- ``None`` (literal text) means "no value" per the spec.

Parsing is hardened via defusedxml against malformed or malicious XML
(SECURITY.md).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from nw_mcp.constants import SUPPORTED_FILE_VERSIONS
from nw_mcp.errors import ProjectParseError, UnsupportedVersionError

ROOT_TAG = "novelWriterXML"
HANDLE_RE = re.compile(r"^[0-9a-fA-F]{13}$")

_TRUE_VALUES = {"yes", "true", "on", "1"}
_FALSE_VALUES = {"no", "false", "off", "0", ""}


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


def validate_handle(handle: str) -> str:
    """Return ``handle`` if it is a valid 13-character hex string."""
    if not HANDLE_RE.match(handle):
        raise ProjectParseError(
            f"Invalid item handle '{handle}' (expected 13 hexadecimal characters)."
        )
    return handle


def parse_project_file(path: Path) -> ParsedProject:
    """Parse ``nwProject.nwx`` into a :class:`ParsedProject`."""
    try:
        tree = SafeET.parse(path)
    except (ET.ParseError, DefusedXmlException) as exc:
        msg = f"{path.name} is not valid XML: {exc}"
        raise ProjectParseError(msg) from exc

    root = tree.getroot()
    if root.tag != ROOT_TAG:
        msg = f"{path.name}: unexpected root element '{root.tag}' (expected '{ROOT_TAG}')."
        raise ProjectParseError(msg)

    file_version = root.get("fileVersion") or ""
    if not file_version:
        msg = f"{path.name}: missing required 'fileVersion' attribute."
        raise ProjectParseError(msg)
    if file_version not in SUPPORTED_FILE_VERSIONS:
        raise UnsupportedVersionError(file_version)

    meta = _parse_meta(root, file_version)
    settings = root.find("settings")
    status_labels = _parse_labels(settings.find("status") if settings is not None else None)
    importance_labels = _parse_labels(settings.find("importance") if settings is not None else None)
    targets = _parse_targets(settings)

    content = root.find("content")
    items = _parse_items(content)

    return ParsedProject(
        meta=meta,
        items=items,
        status_labels=status_labels,
        importance_labels=importance_labels,
        auto_replace=_parse_auto_replace(settings),
        project_target=targets.get("project"),
        project_target_mode=targets.get("mode"),
        daily_target=targets.get("daily"),
        target_skip_roots=targets.get("skip_roots", ()),
        novel_words=_opt_int(content.get("novelWords") if content is not None else None),
        notes_words=_opt_int(content.get("notesWords") if content is not None else None),
        novel_chars=_opt_int(content.get("novelChars") if content is not None else None),
        notes_chars=_opt_int(content.get("notesChars") if content is not None else None),
    )


# --- helpers -----------------------------------------------------------------


def _opt_int(value: str | None) -> int | None:
    if value is None or value.strip() in ("", "None"):
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def _opt_str(value: str | None) -> str | None:
    if value is None or value.strip() in ("", "None"):
        return None
    return value.strip()


def _opt_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    lowered = value.strip().lower()
    if lowered in _TRUE_VALUES:
        return True
    if lowered in _FALSE_VALUES:
        return False
    return None


def _parse_meta(root: ET.Element, file_version: str) -> ProjectMeta:
    project = root.find("project")
    project_id = project.get("id") if project is not None else None

    def node_text(tag: str) -> str | None:
        if project is None:
            return None
        node = project.find(tag)
        return node.text if node is not None else None

    return ProjectMeta(
        file_version=file_version,
        file_revision=_opt_int(root.get("fileRevision")),
        app_version=_opt_str(root.get("appVersion")),
        hex_version=_opt_str(root.get("hexVersion")),
        timestamp=_opt_str(root.get("timeStamp")),
        project_id=_opt_str(project_id),
        name=_opt_str(node_text("name")),
        author=_opt_str(node_text("author")),
        save_count=_opt_int(project.get("saveCount") if project is not None else None),
        auto_count=_opt_int(project.get("autoCount") if project is not None else None),
        edit_time=_opt_int(project.get("editTime") if project is not None else None),
        index_revision=_opt_int(project.get("indexRevision") if project is not None else None),
    )


def _parse_labels(parent: ET.Element | None) -> tuple[LabelEntry, ...]:
    if parent is None:
        return ()
    entries: list[LabelEntry] = []
    for el in parent.findall("entry"):
        key = el.get("key") or ""
        entries.append(
            LabelEntry(
                key=key,
                label=(el.text or "").strip(),
                count=_opt_int(el.get("count")),
                color=_opt_str(el.get("color")),
                shape=_opt_str(el.get("shape")),
            )
        )
    return tuple(entries)


def _parse_auto_replace(settings: ET.Element | None) -> dict[str, str]:
    if settings is None:
        return {}
    node = settings.find("autoReplace")
    if node is None:
        return {}
    return {el.get("key") or "": el.text or "" for el in node.findall("entry")}


def _parse_targets(settings: ET.Element | None) -> dict[str, Any]:
    """Parse the 1.6 target settings (not in the 1.5 spec)."""
    result: dict[str, Any] = {}
    if settings is None:
        return result

    project_target = settings.find("projectTarget")
    if project_target is not None:
        result["project"] = _opt_int(project_target.text)
        result["mode"] = _opt_str(project_target.get("mode"))

    daily_target = settings.find("dailyTarget")
    if daily_target is not None:
        result["daily"] = _opt_int(daily_target.text)

    skip_roots = settings.find("targetSkipRoots")
    if skip_roots is not None:
        result["skip_roots"] = tuple(_opt_str(el.text) or "" for el in skip_roots.findall("entry"))

    return result


def _parse_item_meta(el: ET.Element | None) -> ItemMeta | None:
    if el is None:
        return None
    return ItemMeta(
        expanded=_opt_bool(el.get("expanded")),
        heading=_opt_str(el.get("heading")),
        char_count=_opt_int(el.get("charCount")),
        word_count=_opt_int(el.get("wordCount")),
        para_count=_opt_int(el.get("paraCount")),
        cursor_pos=_opt_int(el.get("cursorPos")),
    )


def _parse_items(content: ET.Element | None) -> tuple[ProjectItem, ...]:
    if content is None:
        return ()

    items: list[ProjectItem] = []
    for el in content.findall("item"):
        handle = el.get("handle") or ""
        try:
            validate_handle(handle)
        except ProjectParseError as exc:
            raise ProjectParseError(f"Invalid item entry: {exc}") from exc

        name_node = el.find("name")
        items.append(
            ProjectItem(
                handle=handle,
                parent=_opt_str(el.get("parent")),
                root=_opt_str(el.get("root")),
                order=_opt_int(el.get("order")),
                item_type=el.get("type") or "",
                item_class=el.get("class") or "",
                layout=_opt_str(el.get("layout")),
                name=(name_node.text or "").strip() if name_node is not None else "",
                status=_opt_str(name_node.get("status") if name_node is not None else None),
                importance=(_opt_str(name_node.get("import") if name_node is not None else None)),
                active=(_opt_bool(name_node.get("active") if name_node is not None else None)),
                meta=_parse_item_meta(el.find("meta")),
            )
        )

    return tuple(_normalize_items(items))


def _normalize_items(items: list[ProjectItem]) -> list[ProjectItem]:
    """Compute missing ``root`` attributes and inherit missing classes.

    Per the spec, ``root`` is saved for efficiency but computed during
    loading when absent, and non-root items may omit ``class`` -- it is
    then set to match the nearest ancestor. Orphaned items (parent handle
    not found) are kept as-is; cycles are refused.
    """
    by_handle = {item.handle: item for item in items}
    normalized: list[ProjectItem] = []

    for item in items:
        root, item_class = item.root, item.item_class
        if root is None or item_class == "":
            seen: set[str] = set()
            ancestors: list[ProjectItem] = []
            current: ProjectItem | None = item
            while current is not None and current.parent is not None:
                if current.parent in seen:
                    msg = f"Cycle in project tree at item '{item.handle}'."
                    raise ProjectParseError(msg)
                seen.add(current.parent)
                current = by_handle.get(current.parent)
                if current is not None:
                    ancestors.append(current)
            top = ancestors[-1] if ancestors else item
            if root is None:
                root = top.handle
            if item_class == "":
                item_class = next((a.item_class for a in reversed(ancestors) if a.item_class), "")
        normalized.append(
            ProjectItem(
                handle=item.handle,
                parent=item.parent,
                root=root,
                order=item.order,
                item_type=item.item_type,
                item_class=item_class,
                layout=item.layout,
                name=item.name,
                status=item.status,
                importance=item.importance,
                active=item.active,
                meta=item.meta,
            )
        )

    return normalized
