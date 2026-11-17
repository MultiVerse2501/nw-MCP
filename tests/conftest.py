"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.constants import PROJECT_FILE_NAME


@pytest.fixture()
def config(tmp_path: Path) -> Config:
    """A config pointed at an empty temp folder (not a real project)."""
    return Config(project_path=tmp_path)


@pytest.fixture()
def project_dir(tmp_path: Path) -> Path:
    """A temp folder containing an (empty) nwProject.nwx."""
    (tmp_path / PROJECT_FILE_NAME).write_text("", encoding="utf-8")
    return tmp_path
