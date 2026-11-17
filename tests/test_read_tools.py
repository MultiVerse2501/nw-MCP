"""Tests for the read-only MCP tool wrappers."""

from __future__ import annotations

from nw_mcp.config import Config
from nw_mcp.mcp_layer import read_tools


def test_info_without_project():
    result = read_tools.get_project_info(Config.from_environ({}))
    assert result["project"] is None
    assert "NW_PROJECT_PATH" in result["error"]
    assert result["server"]["allow_write"] is False


def test_info_for_non_project_folder(config):
    result = read_tools.get_project_info(config)
    assert result["project"]["path_exists"] is True
    assert result["project"]["has_project_file"] is False
    assert result["project"]["locked_by_novelwriter"] is False
    assert "nwProject.nwx" in result["error"]


def test_info_for_valid_project_dir(project_dir):
    result = read_tools.get_project_info(Config(project_path=project_dir))
    assert result["project"]["has_project_file"] is True
    assert result["project"]["locked_by_novelwriter"] is False
    assert "error" not in result
    assert "parser_status" in result


def test_info_reports_lock(project_dir):
    from nw_mcp.constants import LOCK_FILE_NAME

    (project_dir / LOCK_FILE_NAME).write_bytes(b"")
    result = read_tools.get_project_info(Config(project_path=project_dir))
    assert result["project"]["locked_by_novelwriter"] is True
