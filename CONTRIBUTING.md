# Contributing to nw-MCP

Thanks for helping make this tool better. This project is independent from novelWriter, and its
contribution rules are its own.

## Relationship with novelWriter

- **Do not report nw-MCP issues to the novelWriter project.** Use this repository's issue tracker.
  The README disclaimer exists to protect the novelWriter maintainers' time and their stated AI
  policy.
- **If you find a genuine novelWriter bug while using this tool,** report it upstream yourself,
  by hand, following novelWriter's own contribution rules and `AI_POLICY.md`. Do not route
  upstream communication through this project or its tooling.
- **Do not copy novelWriter source code into this repository.** The parser is clean-room: it is
  built from the published File Format Spec only. This keeps the license situation simple (this
  project is MIT; novelWriter is GPL-3.0).

## Development setup

```console
uv sync              # create .venv, install runtime + dev dependencies
uv run pytest        # tests
uv run ruff check .  # lint
uv run ruff format . # formatting (CI enforces it)
```

- Python 3.11+ (CI tests 3.11–3.13 on Windows, macOS and Linux).
- Keep the architecture layers: `storage/` (file format) → `domain/` (analysis) → `mcp_layer/`
  (MCP wrappers). The MCP layer stays thin: validation, output trimming to `NW_MCP_MAX_CHARS`,
  and readable errors.

## Pull requests

1. Add or update tests for parser and storage changes. Test fixtures are small novelWriter
   projects created **by hand in novelWriter** — see `fixtures/README.md`.
2. If you touch file-format handling, update `COMPATIBILITY.md` and
   `src/nw_mcp/constants.py::SUPPORTED_FILE_VERSIONS` together.
3. Tool outputs must stay bounded (`max_chars`) and errors must be readable — no raw tracebacks
   across the MCP boundary.
4. Update `CHANGELOG.md`.
5. Every read-only tool must carry `readOnlyHint: true`; every write tool must carry
   `destructiveHint: true` and honor the lock-file guard, backups and atomic-write rules in
   `SECURITY.md`.
