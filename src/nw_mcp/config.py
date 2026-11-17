"""Server configuration, loaded from environment variables.

All configuration comes from the environment so MCP client configs stay
self-contained. ``--project`` on the command line overrides the project
path after loading; everything else is environment-only for now.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from nw_mcp.constants import DEFAULT_MAX_CHARS
from nw_mcp.errors import NwMcpError

PROJECT_PATH_ENV = "NW_PROJECT_PATH"
ALLOW_WRITE_ENV = "NW_MCP_ALLOW_WRITE"
INCLUDE_ARCHIVE_ENV = "NW_MCP_INCLUDE_ARCHIVE"
MAX_CHARS_ENV = "NW_MCP_MAX_CHARS"

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off", ""}


class ConfigError(NwMcpError):
    """Raised when an environment variable holds an unusable value."""


@dataclass(frozen=True, slots=True)
class Config:
    """Resolved server configuration."""

    project_path: Path | None = None
    allow_write: bool = False
    include_archive: bool = False
    max_chars: int = DEFAULT_MAX_CHARS

    @classmethod
    def from_environ(cls, environ: Mapping[str, str] | None = None) -> Config:
        """Build a config from ``environ`` (defaults to the process environment).

        Missing variables fall back to the documented defaults; a present
        but invalid value raises :class:`ConfigError`. The project path is
        not required to exist here -- tools report that at call time.
        """
        env = os.environ if environ is None else environ

        raw_path = env.get(PROJECT_PATH_ENV, "").strip()
        project_path = Path(os.path.expanduser(raw_path)) if raw_path else None

        allow_write = _parse_bool(ALLOW_WRITE_ENV, env.get(ALLOW_WRITE_ENV), default=False)
        include_archive = _parse_bool(
            INCLUDE_ARCHIVE_ENV, env.get(INCLUDE_ARCHIVE_ENV), default=False
        )

        max_chars = DEFAULT_MAX_CHARS
        raw_max = env.get(MAX_CHARS_ENV)
        if raw_max is not None and raw_max.strip():
            try:
                max_chars = int(raw_max.strip())
            except ValueError as exc:
                msg = f"{MAX_CHARS_ENV} must be an integer, got {raw_max!r}"
                raise ConfigError(msg) from exc
            if max_chars <= 0:
                msg = f"{MAX_CHARS_ENV} must be positive, got {max_chars}"
                raise ConfigError(msg)

        return cls(
            project_path=project_path,
            allow_write=allow_write,
            include_archive=include_archive,
            max_chars=max_chars,
        )


def _parse_bool(name: str, raw: str | None, *, default: bool) -> bool:
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    msg = f"{name} must be one of {sorted(_TRUE_VALUES | _FALSE_VALUES)}, got {raw!r}"
    raise ConfigError(msg)
