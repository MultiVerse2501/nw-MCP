# Security Policy

## Reporting a vulnerability

- **Sensitive reports:** use GitHub's private security advisory feature once the repository is
  public (Security tab → Report a vulnerability). Do not open a public issue for anything that
  could expose user projects.
- **Non-sensitive issues:** open a regular GitHub issue in this repository.

This project is independent from novelWriter. Never report issues with this tool to the
novelWriter project — see the disclaimer in the README.

## Scope and guarantees

- The server talks **stdio only**. No network listener; HTTP transport is not planned.
- **No shell or code execution** of any kind, for any tool.
- The server reads only files inside the configured project folder. The `meta/` folder
  (novelWriter's index cache) is never written and only read if it ever proves useful.
- Document handles are validated against the documented 13-character hex pattern before any file
  access, and resolved paths are checked to stay inside the project folder.
- XML parsing is hardened (defusedxml or equivalent restrictions) against malformed or malicious
  project files.

## Write mode (planned, Phase 4+)

Writing is off by default and only enabled with `NW_MCP_ALLOW_WRITE=1`. When enabled:

- **Lock-file guard:** writes are refused while `nwProject.lock` is present (novelWriter has the
  project open and may rewrite files).
- **Backups:** affected files are copied to a timestamped `.mcp-backups/` folder before every
  write.
- **Atomic writes:** content is written to a temporary file and renamed, so a crash cannot leave a
  half-written file behind.
- **Format version gate:** unknown `nwProject.nwx` format versions force read-only mode or refusal.

## Supported versions

Security fixes target the latest release. Tested novelWriter and file-format versions are listed
in [COMPATIBILITY.md](COMPATIBILITY.md).
