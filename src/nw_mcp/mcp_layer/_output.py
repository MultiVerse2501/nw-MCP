"""Shared output-shaping helpers for the MCP layer.

Every tool and resource bounds its output by ``Config.max_chars`` and
reports expected failures as ``{"error": message}`` so clients can
self-correct. These two helpers implement exactly those conventions and
live here so no MCP-layer module has to reach into another module's
privates (axiomatic-design audit, finding AUD-03).
"""

from __future__ import annotations

import json
from typing import Any


def error(message: str) -> dict[str, Any]:
    """The standard expected-error payload."""
    return {"error": message}


def entries_within(
    entries: list[dict[str, Any]], max_chars: int
) -> tuple[list[dict[str, Any]], bool]:
    """Trim an entry list so its JSON stays under ``max_chars``.

    Returns the kept entries and whether anything was dropped; the
    ``*_count`` fields of callers always reflect the full pre-trim data.
    """
    kept: list[dict[str, Any]] = []
    used = 2  # the "[]" brackets
    for entry in entries:
        size = len(json.dumps(entry, ensure_ascii=False)) + 1
        if kept and used + size > max_chars:
            return kept, True
        kept.append(entry)
        used += size
    return kept, False
