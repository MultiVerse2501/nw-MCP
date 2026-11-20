# Changelog

All notable changes to this project are documented in this file. The format
is based on [Keep a Changelog](https://keepachangelog.com), and the project
aims to follow [Semantic Versioning](https://semver.org).

## [Unreleased]

### Added

- Phase 5 (v0.5 structural writes): opt-in write tools `append_to_document`
  (append prose to one heading section, default the last; a blank separator
  keeps the new text its own paragraph; existing lines are never reflowed),
  `replace_document_text` (exactly one match required; matches that touch
  headings or `@`/`%` metadata lines are refused; multi-line matches adapt
  to the file's line endings), and `create_document` (new 13-hex handle,
  collision-checked; `content/<handle>.md` with a spec-conformant `+++`
  front-matter block whose `textHash` matches novelWriter's own rule; the
  `nwProject.nwx` item block is inserted after the parent's last descendant
  in the file's own indentation and attribute order, with the `items` count
  kept truthful — never a re-serialization). Created documents inherit
  class/status/importance from the parent; heading level is derived from a
  document parent's own level (chapter ## -> scene ###), else H1. Trash
  parents refused. All Phase 4 safety guarantees apply unchanged (lock
  guard, `.mcp-backups/` backup of every touched file, atomic write,
  re-parse verification with automatic rollback that also removes a rolled-
  back new document; `meta/` never written; F9 note in every result).
- Phase 4 (v0.4 safe edits): opt-in write tools `update_synopsis` and
  `update_metadata`, registered only with `NW_MCP_ALLOW_WRITE=1` and
  annotated `destructiveHint`. Each write validates arguments, respects
  the format version gate, refuses while `nwProject.lock` is present,
  backs the file up to a timestamped `.mcp-backups/` folder, writes
  atomically (temp file + fsync + rename), and re-parses to verify —
  restoring the backup automatically on any inconsistency. Prose,
  front matter, line endings and BOM are preserved byte-for-byte;
  `meta/` is never touched (outputs remind the user to rebuild the
  novelWriter index, F9). `@tag` edits are refused by design.
- Phase 3 (v0.3 analysis): `continuity_report`, `character_timeline`,
  `pov_distribution`, `word_count_report` tools plus the
  `check_continuity`, `summarize_chapter`, `review_pacing` and
  `find_plot_threads` prompts.
- Phase 2 (v0.2 story bible): `list_tags`, `get_tag`, `find_scenes`
  tools and the `novelwriter://` project/outline/tags/document
  resources.
- Phase 1 (v0.1 read core): `get_project_info`, `list_tree`,
  `get_outline`, `read_document`, `read_section`, `search_text`.
- Project scaffold: package layout with storage / domain / MCP layers,
  environment-based configuration, project lock-file detection.
- Documentation: README (with the mandatory independence disclaimer),
  SECURITY, COMPATIBILITY, CONTRIBUTING, and the project plan.
- Tests and GitHub Actions CI (ruff lint + format check, pytest matrix on
  Windows / macOS / Linux across Python 3.11-3.13).

### Removed

- Dead `domain/search.py` stub (the working search lives in the
  `search_text` tool layer).

