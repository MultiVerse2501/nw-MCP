"""MCP resources (Phase 2).

Four read-only resources, all JSON payloads identical to the tool results,
bounded by the same ``max_chars``:

- ``novelwriter://project`` -- project metadata (``get_project_info``),
- ``novelwriter://outline`` -- full novel outline with synopses (``get_outline``),
- ``novelwriter://tags`` -- the tag index (``list_tags``),
- ``novelwriter://doc/{handle}`` -- one document (``read_document``);
  ``handle`` must be a 13-character hex string.

Resource functions return JSON strings; expected errors follow the tool
convention (``{"error": message}``) so clients can self-correct.
"""

from __future__ import annotations

import json
from typing import Any

from nw_mcp.config import Config
from nw_mcp.mcp_layer import read_tools


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def project_resource(config: Config) -> str:
    """Project metadata (same payload as ``get_project_info``)."""
    return _json(read_tools.get_project_info(config))


def outline_resource(config: Config) -> str:
    """The full novel outline with synopses (same payload as ``get_outline``)."""
    return _json(read_tools.get_outline(config))


def tags_resource(config: Config) -> str:
    """The tag index (same payload as ``list_tags``)."""
    return _json(read_tools.list_tags(config))


def document_resource(config: Config, handle: str) -> str:
    """One document's paginated text (same payload as ``read_document``)."""
    return _json(read_tools.read_document(config, handle=handle))
