"""Tests for novelWriter project lock-file detection."""

from __future__ import annotations

from pathlib import Path

from nw_mcp.constants import LOCK_FILE_NAME
from nw_mcp.storage.lockfile import is_project_locked, lock_file_path


def test_not_locked_by_default(tmp_path: Path):
    assert is_project_locked(tmp_path) is False


def test_lock_detected_when_present(tmp_path: Path):
    (tmp_path / LOCK_FILE_NAME).write_bytes(b"")
    assert is_project_locked(tmp_path) is True


def test_lock_file_path(tmp_path: Path):
    assert lock_file_path(tmp_path) == tmp_path / LOCK_FILE_NAME


def test_lock_ignored_when_it_is_a_directory(tmp_path: Path):
    # A directory named like the lock file is not a lock; be conservative
    # and treat only real files as locks.
    (tmp_path / LOCK_FILE_NAME).mkdir()
    assert is_project_locked(tmp_path) is False
