# Compatibility

Which novelWriter releases and project file formats this server has been checked against.

## Status matrix

| novelWriter | Project file format | nw-MCP status |
|---|---|---|
| 26.2.3 (PyPI) | 1.6 | development target — parser in progress (Phase 1) |
| any older release | 1.5 and earlier | untested — the version gate refuses them |

## How to check your format version

Open `nwProject.nwx` in a text editor and look at the root element, e.g.
`<project ... fileVersion="1.6">`.

## Version gate policy

- The storage layer refuses projects whose `fileVersion` is not in the tested set above
  (`constants.SUPPORTED_FILE_VERSIONS`). It never guesses how to parse an unknown version.
- The matrix is extended only after real testing: parsing a fixture project created by hand in the
  corresponding novelWriter release, and (once write tools exist) a successful round trip — the
  edited project still opens cleanly in novelWriter with nothing lost.

## Platforms

- Python 3.11, 3.12, 3.13 on Windows, macOS and Linux (CI matrix).
- stdio transport only; any MCP client that launches a local command works.
