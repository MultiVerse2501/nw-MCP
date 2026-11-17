"""Analysis MCP tools (Phase 3).

Thin wrappers over :mod:`nw_mcp.domain.analysis`:
``continuity_report``, ``character_timeline``, ``pov_distribution``,
``word_count_report``. All will be registered with ``readOnlyHint: True``
and will trim output to ``Config.max_chars``.
"""
