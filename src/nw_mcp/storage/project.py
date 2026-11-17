"""Project access layer (Phase 1): open, version-gate, resolve, expose.

Wraps the raw parsers behind one object used by the domain and MCP
layers:

- gate the project folder and its ``fileVersion`` before anything runs,
- expose the parsed project and items in physical order,
- resolve FILE item handles to ``content/*.md`` (legacy ``*.nwd``)
  documents, treating a missing file as an empty document,
- keep no long-lived cache: one ``Project`` per tool call; ``load()``
  caches within the instance only (novelWriter may be open and writing).
"""

from __future__ import annotations

from pathlib import Path

from nw_mcp.constants import CONTENT_DIR_NAME, DOC_FILE_EXTENSIONS, PROJECT_FILE_NAME
from nw_mcp.errors import (
    InvalidHandleError,
    ItemNotFoundError,
    NotAProjectError,
    ProjectNotConfiguredError,
)
from nw_mcp.storage.documents import ParsedDocument, parse_document
from nw_mcp.storage.lockfile import is_project_locked
from nw_mcp.storage.nwx import (
    HANDLE_RE,
    LabelEntry,
    ParsedProject,
    ProjectItem,
    parse_project_file,
)


class Project:
    """A novelWriter project opened read-only."""

    def __init__(self, path: Path | None) -> None:
        if path is None:
            raise ProjectNotConfiguredError(
                "No project configured. Set the NW_PROJECT_PATH environment "
                "variable (or pass --project) to the novelWriter project folder."
            )
        self._path = path
        self._parsed: ParsedProject | None = None

    @property
    def path(self) -> Path:
        return self._path

    @property
    def locked(self) -> bool:
        """True if novelWriter currently has the project open."""
        return is_project_locked(self._path)

    def load(self) -> ParsedProject:
        """Parse (once per instance) and return the project file data."""
        if self._parsed is None:
            project_file = self._path / PROJECT_FILE_NAME
            if not self._path.is_dir() or not project_file.is_file():
                msg = (
                    f"'{self._path}' does not look like a novelWriter project: "
                    f"{PROJECT_FILE_NAME} not found."
                )
                raise NotAProjectError(msg)
            self._parsed = parse_project_file(project_file)
        return self._parsed

    def items(self) -> tuple[ProjectItem, ...]:
        """All project items in physical (tree) order."""
        return self.load().items

    def item(self, handle: str) -> ProjectItem:
        """Return the item with the given handle, validating it first."""
        checked = _checked(handle)
        for candidate in self.items():
            if candidate.handle == checked:
                return candidate
        raise ItemNotFoundError(checked)

    def roots(self) -> list[ProjectItem]:
        """All ROOT items in physical order."""
        return [item for item in self.items() if item.item_type == "ROOT"]

    def children(self, handle: str) -> list[ProjectItem]:
        """Items whose parent is ``handle``, in physical order."""
        return [item for item in self.items() if item.parent == handle]

    def document_path(self, handle: str) -> Path | None:
        """Resolve a handle to an existing content file, if any."""
        for extension in DOC_FILE_EXTENSIONS:
            candidate = self._path / CONTENT_DIR_NAME / f"{handle}{extension}"
            if candidate.is_file():
                return candidate
        return None

    def document(self, handle: str) -> ParsedDocument:
        """Parse the document for ``handle``; missing files are empty docs."""
        checked = _checked(handle)
        doc_path = self.document_path(checked)
        if doc_path is None:
            return ParsedDocument(handle=checked, front_matter=None, sections=(), body_lines=())
        return parse_document(doc_path, checked)

    def status_label(self, key: str | None) -> str | None:
        """Resolve a status key to its label text."""
        return self._label(key, self.load().status_labels)

    def importance_label(self, key: str | None) -> str | None:
        """Resolve an importance key to its label text."""
        return self._label(key, self.load().importance_labels)

    @staticmethod
    def _label(key: str | None, labels: tuple[LabelEntry, ...]) -> str | None:
        if key is None:
            return None
        for entry in labels:
            if entry.key == key:
                return entry.label
        return None


def _checked(handle: str) -> str:
    if not HANDLE_RE.match(handle):
        raise InvalidHandleError(handle)
    return handle
