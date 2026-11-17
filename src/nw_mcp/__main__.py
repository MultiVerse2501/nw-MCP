"""Allow ``python -m nw_mcp`` to start the MCP server."""

from nw_mcp.server import main

if __name__ == "__main__":
    raise SystemExit(main())
