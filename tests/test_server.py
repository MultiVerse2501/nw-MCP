"""Tests for server wiring: registration, annotations, write-tool gating."""

from __future__ import annotations

import asyncio

from nw_mcp.config import Config
from nw_mcp.server import create_server


def _registered_tools(config: Config):
    server = create_server(config)
    return asyncio.run(server.list_tools())


def test_read_only_core_tool_registered():
    names = {tool.name for tool in _registered_tools(Config.from_environ({}))}
    assert "get_project_info" in names


def test_tool_marked_read_only():
    tools = _registered_tools(Config.from_environ({}))
    info = next(tool for tool in tools if tool.name == "get_project_info")
    assert info.annotations is not None
    assert info.annotations.readOnlyHint is True


def test_no_write_tools_without_opt_in():
    # Plan section 7: write tools must not exist unless NW_MCP_ALLOW_WRITE=1.
    names = {tool.name for tool in _registered_tools(Config(allow_write=False))}
    write_prefixes = ("update_", "append_", "replace_", "create_")
    assert not any(name.startswith(write_prefixes) or "write" in name for name in names)
