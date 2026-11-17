"""nw-MCP: an unofficial MCP server for novelWriter.

This server lets AI clients read and analyze novelWriter projects through
the Model Context Protocol. It works directly on the documented project
file format (``nwProject.nwx`` plus ``content/*.nwd``) and never modifies
or bundles the novelWriter application.

This is an independent third-party tool, not affiliated with the
novelWriter project. Writing is off by default and only available when the
user explicitly opts in.
"""

__version__ = "0.1.0"
