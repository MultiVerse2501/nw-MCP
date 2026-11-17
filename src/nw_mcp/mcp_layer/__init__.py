"""MCP layer: thin wrappers turning domain functions into MCP capabilities.

Each wrapper validates input, calls the domain layer, trims output to
``Config.max_chars``, and converts failures into readable error messages.
No domain logic lives here.
"""
