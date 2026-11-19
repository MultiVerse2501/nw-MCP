# Project Plan: Unofficial MCP Server for novelWriter

**Working name:** `nw-MCP`

**Status:** Planning

**Type:** Independent, third-party, open-source tool. Not affiliated with the novelWriter project.

---

## 1. Summary

This MCP server lets AI clients (Claude Desktop, Claude Code, Cursor, VS Code and others) read and analyze novelWriter projects. It works directly on novelWriter's documented file format: `nwProject.nwx` plus the `content/*.nwd` files. It never modifies or bundles novelWriter.

The tool is meant to be an **analysis and continuity assistant**, not an AI co-writer. Writing is off by default and only works when the user explicitly turns it on.

---

## 2. Goals and Non-Goals

### Goals
- Give AI clients a structured, read-only view of a novelWriter project: its tree, outline, documents, tags and references.
- Support continuity and consistency checks, such as POV usage, character appearances, locations and timeline.
- Keep the AI's context small by using outlines and synopses first and loading full text only when needed.
- Never corrupt a user's project.
- Respect novelWriter's AI policy and the people who maintain it.

### Non-Goals
- Changing, forking or patching novelWriter itself.
- Asking the novelWriter project to support MCP or AI features.
- Generating prose by default, or presenting the tool as an "AI writing" product.
- Syncing with a running novelWriter instance. There is no API for this.

---

## 3. Policy and Ethics Compliance

The plan is based on novelWriter's `AI_POLICY.md` (last updated 2026-10-03).

| Policy area | How this project complies |
|---|---|
| Code Contributions | Nothing is submitted to novelWriter. Any upstream bug fix is kept separate, written by hand, and has no AI-attributed commits or AI-specific files. |
| Application Features ("no text generation") | This tool isn't part of novelWriter. It focuses on analysis, which the policy treats as a legitimate use. Writing is opt-in. |
| Discussions and Comments | No AI-written posts in novelWriter's issues, discussions or PRs. Any contact is short, written by hand, in English, and doesn't ask for AI features. |
| Design Work | Doesn't use novelWriter's logo, icons or branding. |
| Scope ("associated projects") | Hosted in our own repository and clearly marked as independent. |

**Required README disclaimer:**
> This is an unofficial, independent tool. It is not affiliated with, endorsed by, or supported by the novelWriter project. novelWriter's maintainers do not support generative AI in creative writing. Please do not report issues with this tool to the novelWriter project.

**Licensing:** The project uses its own clean-room parser, built from the published File Format Spec, and doesn't import novelWriter's GPLv3 code. The license is your choice. MIT, Apache-2.0 and GPLv3 all work.

---

## 4. Architecture

```
┌──────────────────┐   stdio (JSON-RPC)   ┌──────────────────────────────┐
│ AI client        │ ───────────────────► │ MCP server                   │
│ (Claude, Cursor) │ ◄─────────────────── │                              │
└──────────────────┘                      │  ┌────────────────────────┐  │
                                          │  │ MCP layer              │  │
                                          │  │ tools/resources/prompts│  │
                                          │  └──────────┬─────────────┘  │
                                          │  ┌──────────▼─────────────┐  │
                                          │  │ Domain layer           │  │
                                          │  │ outline, tags, search, │  │
                                          │  │ continuity analysis    │  │
                                          │  └──────────┬─────────────┘  │
                                          │  ┌──────────▼─────────────┐  │
                                          │  │ Storage layer          │  │
                                          │  │ .nwx parser, .nwd      │  │
                                          │  │ parser, lock checks,   │  │
                                          │  │ safe writer (opt-in)   │  │
                                          │  └──────────┬─────────────┘  │
                                          └─────────────┼────────────────┘
                                                        ▼
                                          novelWriter project folder
                                          ├── nwProject.nwx
                                          ├── content/*.nwd
                                          └── meta/
```

### Layers
1. **Storage layer**
   - Parses `nwProject.nwx` into a tree of items with handle, parent, root, order, type, class, layout, title and status.
   - Parses `.nwd` documents into headings, metadata keywords (`@pov`, `@char`, `@location` and so on), synopsis and comment lines, and body text.
   - Checks the format version and refuses to run on versions it hasn't been tested against.
   - Detects the project lock file to see whether novelWriter has the project open.
   - Treats the `meta/` index cache as off-limits. It is never written and is only read if that turns out to be useful.
2. **Domain layer**
   - Builds the novel outline (part, chapter, scene) in project order.
   - Builds the tag index (where each tag is defined and where it's referenced).
   - Runs search and continuity analysis.
   - Leaves out Trash and Archive by default.
3. **MCP layer**
   - Thin wrappers that turn domain functions into MCP tools, resources and prompts.
   - Handles output size limits, pagination and readable error messages.

### Tech stack
- **Language:** Python 3.11+, which matches novelWriter's ecosystem and its users.
- **SDK:** official MCP Python SDK (FastMCP).
- **XML:** standard-library `xml.etree.ElementTree`, or `defusedxml` for hardening.
- **Transport:** stdio, since this is a local tool. Streamable HTTP isn't planned.
- **Packaging:** PyPI, so users can run it with `uvx mcp-server-for-novelwriter`.

---

## 5. Configuration

| Variable | Default | Purpose |
|---|---|---|
| `NW_PROJECT_PATH` | *(required)* | Path to the novelWriter project folder |
| `NW_MCP_ALLOW_WRITE` | `0` | Turns on write tools (Phase 3+) |
| `NW_MCP_INCLUDE_ARCHIVE` | `0` | Includes Archive items in results |
| `NW_MCP_MAX_CHARS` | e.g. `40000` | Maximum characters per tool response |

Support for multiple projects (a list of paths) is a possible later feature.

---

## 6. MCP Capabilities

### 6.1 Tools: Read-only (core)

| Tool | Description |
|---|---|
| `get_project_info` | Title, author, format version, word and character counts, item counts |
| `list_tree` | Project hierarchy with handles, titles, classes and status. Can be filtered by root or class |
| `get_outline` | Novel headings in order, with synopses and POV. Can be limited to a part or chapter |
| `read_document` | Full text of one document by handle or title, paginated |
| `read_section` | Text of a single chapter or scene heading section |
| `search_text` | Full-text or regex search with short snippets |
| `list_tags` | All defined tags, grouped by class (characters, locations, plot and so on) |
| `get_tag` | The note that defines a tag, plus every place it's referenced |
| `find_scenes` | Filters scenes by `pov`, `focus`, `char`, `location`, `plot` or `time` |

All read tools are marked `readOnlyHint: true`.

### 6.2 Tools: Analysis

| Tool | Description |
|---|---|
| `continuity_report` | Lists undefined tags, unused tags, scenes with no POV, and missing synopses |
| `character_timeline` | A character's appearances in story order, with locations |
| `pov_distribution` | Scene and word counts for each POV character |
| `word_count_report` | Word counts by part, chapter and scene, compared with targets |

### 6.3 Tools: Write (opt-in, later phases)

| Tool | Risk | Notes |
|---|---|---|
| `update_synopsis` | Low | Edits only the `%Synopsis:` line |
| `update_metadata` | Low | Adds or edits `@` keyword lines |
| `append_to_document` | Medium | Changes one `.nwd` file only |
| `replace_document_text` | Medium-High | Requires an exact match on existing text, for safety |
| `create_document` | High | Needs a new unique handle, a matching `.nwx` entry and correct attributes |

All write tools:
- Only exist when `NW_MCP_ALLOW_WRITE=1`.
- Are marked `destructiveHint: true` so clients ask the user to confirm.
- Refuse to run if the project lock file is present.
- Make a timestamped backup before every write.
- Write atomically: write to a temporary file, then rename it.

### 6.4 Resources

| URI | Content |
|---|---|
| `novelwriter://project` | Project metadata |
| `novelwriter://outline` | Full novel outline with synopses |
| `novelwriter://tags` | Tag index |
| `novelwriter://doc/{handle}` | A single document (template resource) |

### 6.5 Prompts

| Prompt | Purpose |
|---|---|
| `check_continuity` | Check a character or location for consistency across scenes |
| `summarize_chapter` | Summarize a chapter from its synopses and text |
| `review_pacing` | Analyze scene lengths and POV rotation |
| `find_plot_threads` | Follow a `@plot` tag through the story |

These prompts focus on analysis. No "write the next scene" prompts ship by default.

---

## 7. Safety and Data Integrity

1. **Read-only by default.** Write tools aren't even registered unless the user enables them.
2. **Lock-file guard.** If novelWriter has the project open, writes are refused, because the running app may overwrite changes.
3. **Backups.** Every write first copies the affected files to a `.mcp-backups/` folder, or asks the user to rely on git or novelWriter's built-in backup.
4. **Atomic writes** so a crash can't leave half-written files.
5. **Input validation.** Handles must match a 13-character hex pattern, and paths must stay inside the project folder.
6. **Format version gate.** Unknown `.nwx` versions get read-only mode or are refused.
7. **Hardened XML parsing** to protect against malformed or malicious XML.
8. **No shell or code execution** of any kind.

---

## 8. Testing Strategy

- **Fixture projects:** small sample projects created *by hand in novelWriter*, covering different format versions, nested folders, Trash and Archive, all tag types and edge cases.
- **Unit tests:** `.nwx` parsing, `.nwd` parsing, tag index, outline ordering.
- **Round-trip tests (write phases):** after an MCP write, the project must still open cleanly in novelWriter with nothing lost.
- **MCP Inspector:** manual checks of every tool's schema and output.
- **Client testing:** real tasks from a coding agent over standard MCP (e.g. Claude Code, ZCode, Cursor agent mode), checking whether the model picks the right tools. Improve tool descriptions based on what you see. A coding agent passing real tasks is the acceptance gate; checks in Claude Desktop or other chat clients are optional extras.
- **CI:** GitHub Actions in our own repo across Python versions and operating systems (Windows, macOS, Linux).

---

## 9. Roadmap

| Phase | Version | Scope | Done when |
|---|---|---|---|
| **0. Research** | — | Study the File Format Spec, create fixture projects, choose a name and license | Parser design written down |
| **1. Read core** | v0.1 | Storage layer and core read tools: info, tree, outline, read, search | Works in Inspector and a coding agent over standard MCP with a real project |
| **2. Story bible** | v0.2 | Tag index, `get_tag`, `find_scenes`, resources | Can answer "every scene with X at location Y" |
| **3. Analysis** | v0.3 | Continuity report, timelines, POV and word-count reports, prompts | Useful continuity output on a full-length novel |
| **4. Safe edits** | v0.4 | Opt-in metadata and synopsis edits, lock guard, backups | Round-trip tests pass and novelWriter opens edited projects |
| **5. Structural writes** | v0.5 | `append`, `replace`, `create_document` | `.nwx` stays valid after creating documents |
| **6. Release** | v1.0 | PyPI package, docs, MCP Registry listing | Public release with disclaimer and sample configs |

---

## 10. Documentation Deliverables

- **README:** what the tool does and doesn't do, the disclaimer, install steps (`uvx`), sample client configs, and the environment variables.
- **SECURITY.md:** how write mode works, backups, and how to report vulnerabilities.
- **COMPATIBILITY.md:** tested novelWriter and file-format versions.
- **CONTRIBUTING.md:** rules for this repo. These are separate from novelWriter's rules and should point contributors there for anything upstream.

---

## 11. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| File format changes in a new novelWriter release | Broken parsing or corrupted writes | Version gate, compatibility matrix, watching novelWriter releases |
| User edits while novelWriter is open | Lost work | Lock-file guard and clear warnings |
| Long novels overflow the AI's context | Poor results | Outline-first design, pagination, character limits |
| Seen as going against novelWriter's values | Reputation and community friction | Analysis focus, opt-in writes, clear disclaimer, no presence in their spaces |
| Users report bugs to novelWriter by mistake | Extra burden on the maintainer | Disclaimer and our own issue tracker in an obvious place |
| GPL code accidentally copied in | Licensing problems | Clean-room parser built only from the spec |

---

## 12. Open Questions

- Should the tool read novelWriter's `meta/` index cache for speed, or always parse the documents? Parsing is safer, the cache is faster.
- Should multiple projects be supported in one server?
- Which novelWriter versions and file formats will be officially supported at launch?
- Will write features ship at all in v1.0, or stay experimental?
- Should the tool read novelWriter's word-count targets and status labels from the project file?

---

## 13. Key References

- novelWriter repository: `github.com/saga-soft/novelWriter`
- novelWriter AI policy: `github.com/saga-soft/novelWriter/blob/main/AI_POLICY.md`
- Storage docs: `novelwriter.io/docs/tech_storage.html`
- novelWriter File Format Spec (PDF; use the newest version available)
- MCP spec and SDKs: `modelcontextprotocol.io`, `github.com/modelcontextprotocol`