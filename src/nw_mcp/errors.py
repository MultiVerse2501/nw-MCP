"""Readable error types shared across layers.

MCP tool wrappers catch :class:`NwMcpError` and convert it into a
structured ``{"error": message}`` result so clients can self-correct.
Anything else escaping a tool is a bug in this server, not in the input.
"""

from __future__ import annotations

from pathlib import Path

from nw_mcp.constants import LOCK_FILE_NAME, SUPPORTED_FILE_VERSIONS


class NwMcpError(Exception):
    """Base class for expected, readable server errors."""


class ProjectNotConfiguredError(NwMcpError):
    """No project folder is configured (NW_PROJECT_PATH unset)."""


class NotAProjectError(NwMcpError):
    """The configured folder is not a novelWriter project."""


class ProjectParseError(NwMcpError):
    """The project file could not be parsed."""


class UnsupportedVersionError(ProjectParseError):
    """The project file format version is not supported."""

    def __init__(self, version: str) -> None:
        self.version = version
        supported = ", ".join(SUPPORTED_FILE_VERSIONS)
        super().__init__(
            f"Project file format version '{version}' is not supported by "
            f"this server (supported: {supported}). See COMPATIBILITY.md."
        )


class InvalidHandleError(NwMcpError):
    """A document handle is not a valid 13-character hex string."""

    def __init__(self, handle: str) -> None:
        self.handle = handle
        super().__init__(
            f"'{handle}' is not a valid document handle (expected 13 hexadecimal characters)."
        )


class ItemNotFoundError(NwMcpError):
    """No project item matches the given identifier."""

    def __init__(self, handle: str) -> None:
        self.handle = handle
        super().__init__(f"No project item with handle '{handle}'.")


class AmbiguousTitleError(NwMcpError):
    """A title matches more than one project item."""

    def __init__(self, title: str, candidates: list[str]) -> None:
        self.title = title
        listing = ", ".join(candidates)
        super().__init__(
            f"Title '{title}' matches multiple documents: {listing}. Use a document handle instead."
        )


class TagNotFoundError(NwMcpError):
    """No tag with this name is defined anywhere in the project."""

    def __init__(self, tag: str) -> None:
        self.tag = tag
        super().__init__(
            f"No tag '{tag}' is defined in this project. Use list_tags to see defined tags."
        )


class ProjectLockedError(NwMcpError):
    """novelWriter has the project open, so writes are refused."""

    def __init__(self, project_path: Path) -> None:
        self.project_path = project_path
        super().__init__(
            f"Project is locked: '{project_path / LOCK_FILE_NAME}' exists, so "
            "novelWriter has the project open and may rewrite files at any "
            "moment. Close the project in novelWriter first, then retry."
        )


class WriteError(NwMcpError):
    """A write operation was refused or failed its post-write verification."""
