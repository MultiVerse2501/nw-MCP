# nw-MCP — Unofficial MCP server for novelWriter

**Status:** phases 1–4 implemented (read core, story bible, analysis, opt-in safe edits);
structural writes (v0.5) and the release packaging (v1.0) are not implemented yet.
See the [roadmap](#roadmap) for what lands in which phase.

> [!IMPORTANT]
> This is an unofficial, independent tool. It is not affiliated with, endorsed by, or supported by
> the novelWriter project. novelWriter's maintainers do not support generative AI in creative
> writing. Please do not report issues with this tool to the novelWriter project.

## What it is

nw-MCP is a [Model Context Protocol](https://modelcontextprotocol.io) server that lets AI clients
(Claude Desktop, Claude Code, VS Code, Cursor and others) read and analyze novelWriter projects.
It works directly on novelWriter's documented file format — `nwProject.nwx` plus the
`content/*.md` document files — and never modifies or bundles novelWriter.

It is an **analysis and continuity assistant**, not an AI co-writer. Reading and analysis are the
core; writing tools are off by default and only work when you explicitly set
`NW_MCP_ALLOW_WRITE=1`.

### Capabilities

- **Project overview** — title, author, word counts, project tree with statuses.
- **Outline-first reading** — parts, chapters and scenes in order, with synopses and POV, so the
  AI's context stays small. Full text is loaded only on demand, paginated.
- **Story bible** — all `@char`, `@location`, `@plot`, `@object`, `@entity` and other tags, where
  each is defined, and where it is referenced.
- **Continuity analysis** — undefined and unused tags, scenes without POV, missing synopses,
  character timelines, POV distribution, word-count targets.
- **Opt-in safe edits (v0.4)** — with `NW_MCP_ALLOW_WRITE=1`: `update_synopsis` and
  `update_metadata` edit only `%Synopsis:` / `@keyword:` lines of one heading section. Every write
  is guarded by a lock-file check, backed up to a timestamped `.mcp-backups/` folder, written
  atomically, and verified by re-parsing (auto-restored on any inconsistency). The novelWriter
  index is never written — rebuild it (F9) after edits.
- **Structural writes (v0.5)** — with `NW_MCP_ALLOW_WRITE=1`: `append_to_document` appends prose
  paragraphs to one heading section (never reflowing existing lines), `replace_document_text`
  replaces one exact, unique match (refusing 0 or several matches, and any contact with headings
  or `@`/`%` metadata lines), and `create_document` adds a new document to the tree — a
  spec-conformant `content/<handle>.md` plus a minimal, style-preserving `nwProject.nwx` edit.
  Prose-only payloads: lines starting with `#`, `@` or `%` are refused everywhere. Same safety
  pipeline as v0.4; Trash parents refused.

### What it will not do

- Modify, fork or patch novelWriter itself.
- Generate prose by default, or present itself as an "AI writing" product.
- Sync with a running novelWriter instance — there is no API for this.
- Touch the `meta/` folder (novelWriter's own index cache).

## Install

### From PyPI (planned for v1.0)

```console
uvx mcp-server-for-novelwriter
```

### From source

```console
git clone <repo-url> nw-MCP
cd nw-MCP
uv sync
```

The server entry point is `novelwriter-mcp` (or `python -m nw_mcp`). Requires Python 3.11+.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `NW_PROJECT_PATH` | *(required)* | Path to the novelWriter project folder |
| `NW_MCP_ALLOW_WRITE` | `0` | Turns on write tools (Phase 4+) |
| `NW_MCP_INCLUDE_ARCHIVE` | `0` | Includes Archive items in results |
| `NW_MCP_MAX_CHARS` | `40000` | Maximum characters per tool response |

`--project PATH` overrides `NW_PROJECT_PATH` on the command line.

Sample client configs live in [`examples/`](examples/):

- [`examples/claude-desktop-config.json`](examples/claude-desktop-config.json) — Claude Desktop,
  running from PyPI via `uvx` (after v1.0).
- [`examples/claude-desktop-config-from-source.json`](examples/claude-desktop-config-from-source.json) —
  Claude Desktop, running from a source checkout.
- [`examples/vscode-mcp.json`](examples/vscode-mcp.json) — VS Code.

## Trying it out

With [MCP Inspector](https://github.com/modelcontextprotocol/inspector). Run these from the repo
checkout so the relative `.venv/...` path resolves — from anywhere else, use the absolute path to
the exe (`D:\...\nw-MCP\.venv\Scripts\novelwriter-mcp.exe`).

UI mode — set `NW_PROJECT_PATH` in the environment panel:

```console
npx @modelcontextprotocol/inspector .venv/Scripts/novelwriter-mcp.exe
```

Headless (CLI mode) — the Inspector does not forward your shell environment to the server, so use
`--project` (or `env` in a client config). Point it at a real novelWriter project folder (the
folder containing `nwProject.nwx`):

```console
npx @modelcontextprotocol/inspector --cli .venv/Scripts/novelwriter-mcp.exe --project C:/path/to/MyNovel.nw --method tools/call --tool-name get_project_info
```

## Safety

1. **Read-only by default.** Write tools are not even registered unless you enable them.
2. **Lock-file guard.** If novelWriter has the project open (`nwProject.lock` present), writes are
   refused — a running novelWriter may overwrite files at any moment.
3. **Backups.** Every write first copies affected files to `.mcp-backups/`.
4. **Atomic writes.** Temp file, then rename, so a crash cannot leave half-written files.
5. **Input validation.** Handles must match the documented 13-character hex pattern; paths must
   stay inside the project folder.
6. **Format version gate.** Unknown `nwProject.nwx` versions get read-only mode or are refused.
7. **Hardened XML parsing** and **no shell or code execution** of any kind.

See [SECURITY.md](SECURITY.md) for details and [COMPATIBILITY.md](COMPATIBILITY.md) for tested
novelWriter / file-format versions.

## Roadmap

| Phase | Version | Scope |
|---|---|---|
| 0. Research | — | File Format Spec study, fixture projects, name and license |
| 1. Read core | v0.1 | Storage layer; info, tree, outline, read, search tools |
| 2. Story bible | v0.2 | Tag index, `get_tag`, `find_scenes`, resources |
| 3. Analysis | v0.3 | Continuity report, timelines, POV and word-count reports, prompts |
| 4. Safe edits | v0.4 | Opt-in metadata and synopsis edits, lock guard, backups |
| 5. Structural writes | v0.5 | `append`, `replace`, `create_document` |
| 6. Release | v1.0 | PyPI package, docs, MCP Registry listing |

The detailed plan is in [high-level-plan.md](high-level-plan.md).

## Development

```console
uv sync            # create .venv and install dev dependencies
uv run pytest      # run the test suite
uv run ruff check .  # lint
uv run ruff format . # format
```

Layout (src layout, clean-room parser — no novelWriter code is imported):

```
src/nw_mcp/
├── storage/     # .nwx / document parsers, lock-file checks, safe writer (opt-in)
├── domain/      # outline, tag index, search, continuity analysis
└── mcp_layer/   # thin MCP tool/resource/prompt wrappers, output limits
```

## License

MIT — see [LICENSE](LICENSE). novelWriter itself is a separate project under GPL-3.0; this tool
neither imports nor bundles its code.
