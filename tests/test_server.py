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
    "list_tags",
    "get_tag",
    "find_scenes",
    "continuity_report",
    "character_timeline",
    "pov_distribution",
    "word_count_report",
}

EXPECTED_PROMPTS = {"check_continuity", "summarize_chapter", "review_pacing", "find_plot_threads"}

EXPECTED_RESOURCES = {"novelwriter://project", "novelwriter://outline", "novelwriter://tags"}
EXPECTED_RESOURCE_TEMPLATES = {"novelwriter://doc/{handle}"}


def _registered_tools(config: Config):
    server = create_server(config)
    return asyncio.run(server.list_tools())


def _registered_resources(config: Config):
    server = create_server(config)
    return (
        asyncio.run(server.list_resources()),
        asyncio.run(server.list_resource_templates()),
    )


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


def test_write_tools_registered_on_opt_in():
    # Phase 4+5: the five write tools exist only with allow_write.
    write_names = {
        "update_synopsis",
        "update_metadata",
        "append_to_document",
        "replace_document_text",
        "create_document",
    }
    tools = _registered_tools(Config(allow_write=True))
    names = {tool.name for tool in tools}
    assert write_names <= names
    for tool in tools:
        if tool.name in write_names:
            assert tool.annotations is not None
            assert tool.annotations.destructiveHint is True
            assert tool.annotations.readOnlyHint is False
            assert tool.description, f"{tool.name} is missing a description"


def test_tool_descriptions_present():
    tools = _registered_tools(Config.from_environ({}))
    for tool in tools:
        if tool.name in EXPECTED_TOOLS:
            assert tool.description, f"{tool.name} is missing a description"


def test_all_resources_registered():
    resources, templates = _registered_resources(Config.from_environ({}))
    assert {str(resource.uri) for resource in resources} == EXPECTED_RESOURCES
    assert {template.uriTemplate for template in templates} == EXPECTED_RESOURCE_TEMPLATES


def test_resource_descriptions_present():
    resources, templates = _registered_resources(Config.from_environ({}))
    for resource in resources:
        assert resource.description, f"{resource.uri} is missing a description"
    for template in templates:
        assert template.description, f"{template.uriTemplate} is missing a description"


def test_resources_list_advertises_templates_on_wire():
    # Regression test for the mcp 1.19.x shim in server.py: the low-level
    # resources/list handler must include resourceTemplates, not only the
    # static resources (the MCP spec returns both in one result).
    from mcp import types as mcp_types

    server = create_server(Config.from_environ({}))
    handler = server._mcp_server.request_handlers[mcp_types.ListResourcesRequest]
    request = mcp_types.ListResourcesRequest(method="resources/list", params=None)
    result = asyncio.run(handler(request)).root  # ServerResult is a RootModel here

    assert {str(r.uri) for r in result.resources} == EXPECTED_RESOURCES
    assert {str(t.uriTemplate) for t in result.resourceTemplates} == EXPECTED_RESOURCE_TEMPLATES


# --- Phase 3 prompts ---------------------------------------------------------------


def _registered_prompts(config: Config):
    server = create_server(config)
    return asyncio.run(server.list_prompts())


def test_all_prompts_registered():
    prompts = _registered_prompts(Config.from_environ({}))
    assert {prompt.name for prompt in prompts} == EXPECTED_PROMPTS


def test_prompt_descriptions_present():
    for prompt in _registered_prompts(Config.from_environ({})):
        assert prompt.description, f"{prompt.name} is missing a description"


def test_prompt_call_returns_user_message(analysis_project_path):
    from pathlib import Path

    server = create_server(Config(project_path=Path(analysis_project_path)))
    result = asyncio.run(server.get_prompt("review_pacing"))
    assert result.messages, "prompt returned no messages"
    text = result.messages[0].content.text
    assert "pacing" in text.lower()
    assert '"jane"' in text
