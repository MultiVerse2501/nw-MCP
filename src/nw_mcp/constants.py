"""Project-wide constants: file names, supported format versions, limits.

Values here describe the novelWriter file format on disk, as documented in
the File Format Spec and verified against an installed release. They live
in one place so the storage layer can version-gate cleanly.
"""

from __future__ import annotations

SERVER_NAME = "novelwriter-mcp"

# --- novelWriter project layout (documented file format) --------------------
# <project folder>/
# ├── nwProject.nwx        project XML: metadata + item tree
# ├── nwProject.lock       present while novelWriter has the project open
# ├── content/             one document file per FILE item
# ├── ToC.txt              plain-text table of documents (app-generated)
# └── meta/                novelWriter's own index cache

PROJECT_FILE_NAME = "nwProject.nwx"
LOCK_FILE_NAME = "nwProject.lock"
CONTENT_DIR_NAME = "content"
META_DIR_NAME = "meta"

# Document file extensions, tried in order: current releases (format 1.6,
# app 26.2.3) write `.md`; older releases wrote `.nwd`.
DOC_FILE_EXTENSIONS: tuple[str, ...] = (".md", ".nwd")

# The meta/ folder holds novelWriter's index cache. This server must never
# write to it, and only reads it if that ever turns out to be useful.
OFF_LIMITS_DIR_NAMES = (META_DIR_NAME,)

# Write tools (Phase 4+) copy every file they touch here (inside the
# project folder, timestamped subfolder per write) before modifying it.
BACKUP_DIR_NAME = ".mcp-backups"

# --- Format version gate ----------------------------------------------------
# Project file format versions this server has been checked against.
# novelWriter 26.2.3 writes fileVersion="1.6" (verified against the
# installed PyPI release). Extend only after testing a version for real;
# see COMPATIBILITY.md.
SUPPORTED_FILE_VERSIONS: tuple[str, ...] = ("1.6",)

# --- Output limits ----------------------------------------------------------

DEFAULT_MAX_CHARS = 40_000
