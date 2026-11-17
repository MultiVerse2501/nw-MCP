"""Project access layer (Phase 1): open, version-gate, cache, expose.

Wraps the raw parsers behind one object used by the domain and MCP
layers:

- resolve the project folder and its required files,
- gate on ``fileVersion`` (``constants.SUPPORTED_FILE_VERSIONS``) before
  anything else runs,
- expose parsed data with light caching; documents are read on demand,
  and no long-lived cache is kept until invalidation is designed,
- refuse anything inside ``meta/`` -- novelWriter's own index cache.
"""

from __future__ import annotations

from pathlib import Path

from nw_mcp.storage.nwx import ParsedProject


class Project:
    """A novelWriter project opened read-only (Phase 1)."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    # Phase 1 adds: load() with the version gate, items(), document(handle).
    def load(self) -> ParsedProject:
        """Parse and cache the project file (Phase 1)."""
        raise NotImplementedError("Project loading lands in Phase 1.")
