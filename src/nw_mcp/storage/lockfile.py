"""Lock-file detection for the novelWriter project.

novelWriter creates ``nwProject.lock`` inside the project folder while it
has the project open, and removes it on close. While the lock exists, this
server must refuse to write (see SECURITY.md): novelWriter may rewrite
files at any moment. Reading is still considered safe.

The lock file's contents are an implementation detail of novelWriter and
are intentionally not parsed here; presence is all this layer needs.
"""

from __future__ import annotations

from pathlib import Path

from nw_mcp.constants import LOCK_FILE_NAME


def lock_file_path(project_path: Path) -> Path:
    """Return the path of the lock file inside ``project_path``."""
    return project_path / LOCK_FILE_NAME


def is_project_locked(project_path: Path) -> bool:
    """Return True if novelWriter appears to have the project open."""
    return lock_file_path(project_path).is_file()
