"""Read-only MCP tools (Phase 1 core).

Planned tools: ``get_project_info``, ``list_tree``, ``get_outline``,
``read_document``, ``read_section``, ``search_text``, ``list_tags``,
``get_tag``, ``find_scenes``. All are registered with
``readOnlyHint: True``.

Tool functions here receive the server-side :class:`Config` through a
closure when registered; client-callable arguments are only the documented
tool parameters, never configuration.
"""

from __future__ import annotations

from typing import Any

from nw_mcp import __version__
from nw_mcp.config import Config
from nw_mcp.constants import PROJECT_FILE_NAME, SERVER_NAME
from nw_mcp.storage.lockfile import is_project_locked


def get_project_info(config: Config) -> dict[str, Any]:
    """Report basic project status without parsing project XML.

    Scaffold implementation: validates the configured path and reports
    what is visible on disk (project file, lock file). Rich metadata
    (title, author, counts) arrives with the Phase 1 parser.
    """
    server = {
        "name": SERVER_NAME,
        "version": __version__,
        "allow_write": config.allow_write,
    }
    if config.project_path is None:
        return {
            "server": server,
            "project": None,
            "error": (
                "No project configured. Set the NW_PROJECT_PATH environment "
                "variable (or pass --project) to the novelWriter project folder."
            ),
        }

    path = config.project_path
    project_file = path / PROJECT_FILE_NAME
    info = {
        "path": str(path),
        "path_exists": path.is_dir(),
        "has_project_file": project_file.is_file(),
        "locked_by_novelwriter": is_project_locked(path),
    }
    result: dict[str, Any] = {"server": server, "project": info}
    if not project_file.is_file():
        result["error"] = (
            f"'{path}' does not look like a novelWriter project: {PROJECT_FILE_NAME} not found."
        )
    else:
        result["parser_status"] = "Storage layer not implemented yet (Phase 1)."
    return result
