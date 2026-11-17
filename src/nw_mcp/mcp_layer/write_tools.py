"""Opt-in write tools (Phase 4/5).

Nothing here is registered unless the server is started with
``NW_MCP_ALLOW_WRITE=1`` (plan section 7: write tools must not exist at
all otherwise).

Planned tools and their risk classification:

- ``update_synopsis`` (low) -- edits only the ``%Synopsis:`` line.
- ``update_metadata`` (low) -- adds or edits ``@`` keyword lines.
- ``append_to_document`` (medium) -- changes one ``.nwd`` file only.
- ``replace_document_text`` (medium-high) -- requires an exact match on
  existing text, for safety.
- ``create_document`` (high) -- needs a new unique handle, a matching
  ``nwProject.nwx`` entry and correct attributes.

Every write tool must, before touching anything:

1. Refuse while the project lock file is present
   (:func:`nw_mcp.storage.lockfile.is_project_locked`).
2. Back up affected files to a timestamped ``.mcp-backups/`` folder.
3. Write atomically: temporary file, then rename.
4. Carry ``destructiveHint: True`` so clients ask the user to confirm.
5. Validate document handles (13-character hex) and keep paths inside the
   project folder (SECURITY.md).
"""
