"""MCP server wiring and entry point.

Creates the FastMCP instance and registers tools, resources and prompts
phase by phase: read-only core first (Phase 1), analysis (Phase 3), and
opt-in write tools only when ``NW_MCP_ALLOW_WRITE=1`` (Phase 4+). Runs on
stdio: this is a local, single-user tool.
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from nw_mcp import __version__
from nw_mcp.config import Config
from nw_mcp.constants import SERVER_NAME
from nw_mcp.mcp_layer import read_tools

INSTRUCTIONS = """\
Unofficial MCP server for novelWriter projects.

This server reads and analyzes novelWriter projects (nwProject.nwx and
content/*.md documents) as an analysis and continuity assistant. Writing
is off by default and only available when the user explicitly enables it.

Prefer outlines and synopses over full text, and load full documents only
when needed: they can be large, and keeping context small matters.
"""

logger = logging.getLogger(__name__)


def create_server(config: Config) -> FastMCP:
    """Create the MCP server with tools registered per configuration."""
    mcp = FastMCP(name=SERVER_NAME, instructions=INSTRUCTIONS)

    # --- Read-only core (Phase 1) -------------------------------------------

    @mcp.tool(
        name="get_project_info",
        description=(
            "Report basic status of the configured novelWriter project: "
            "path, project file presence, and whether novelWriter currently "
            "has the project open (lock file present)."
        ),
        annotations={"readOnlyHint": True},
    )
    def get_project_info() -> dict[str, Any]:
        return read_tools.get_project_info(config)

    # --- Opt-in write tools (Phase 4+) --------------------------------------
    # Registered only when the user asked for them (plan section 7: write
    # tools must not exist at all unless NW_MCP_ALLOW_WRITE=1).
    # if config.allow_write:
    #     write_tools.register(mcp, config)

    return mcp


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: parse arguments, build the server, run on stdio."""
    parser = argparse.ArgumentParser(
        prog=SERVER_NAME,
        description="Unofficial MCP server for novelWriter projects.",
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=None,
        metavar="PATH",
        help="Path to the novelWriter project folder (overrides NW_PROJECT_PATH).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{SERVER_NAME} {__version__}",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(levelname)s %(name)s: %(message)s",
    )

    config = Config.from_environ()
    if args.project is not None:
        config = replace(config, project_path=args.project)

    mcp = create_server(config)
    logger.info(
        "Starting %s %s (project: %s)",
        SERVER_NAME,
        __version__,
        config.project_path or "not configured",
    )
    mcp.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
