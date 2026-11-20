"""Domain layer: story-aware analysis over the parsed project.

Builds the outline and tag index, runs continuity and word-count analysis.
Trash and Archive roots are excluded from results by default
(``NW_MCP_INCLUDE_ARCHIVE=1`` covers Archive).
"""
