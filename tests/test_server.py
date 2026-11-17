"""Tests for server wiring: registration, annotations, write-tool gating."""

from __future__ import annotations

import asyncio

from nw_mcp.config import Config
from nw_mcp.server import create_server

EXPECTED_TOOLS = {
    "get_project_info",
    "list_tree",
    "get_outline",
    "read_document",
    "read_section",
    "search_text",
}


def _registered_tools(config: Config):
    server = create_server(config)
    return asyncio.run(server.list_tools())


def test_all_read_only_tools_registered():
    names = {tool.name for tool in _registered_tools(Config.from_environ({}))}
    assert names >= EXPECTED_TOOLS


def test_all_tools_marked_read_only():
    tools = _registered_tools(Config.from_environ({}))
    for tool in tools:
        if tool.name in EXPECTED_TOOLS:
            assert tool.annotations is not None
            assert tool.annotations.readOnlyHint is True


def test_no_write_tools_without_opt_in():
    # Plan section 7: write tools must not exist unless NW_MCP_ALLOW_WRITE=1.
    names = {tool.name for tool in _registered_tools(Config(allow_write=False))}
    write_prefixes = ("update_", "append_", "replace_", "create_")
    assert not any(name.startswith(write_prefixes) or "write" in name for name in names)


def test_tool_descriptions_present():
    tools = _registered_tools(Config.from_environ({}))
    for tool in tools:
        if tool.name in EXPECTED_TOOLS:
            assert tool.description, f"{tool.name} is missing a description"
