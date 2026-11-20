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

## Word-count semantics (analysis tools)

The Phase 3 analysis tools (`word_count_report`, `pov_distribution`,
`character_timeline`) count words themselves: whitespace-split prose of
each section, excluding heading lines and `@`/`%` metadata lines. This
is *not* identical to novelWriter's own counting (which weights headings
and splits words slightly differently), so computed totals diverge from
the numbers recorded in `nwProject.nwx` (`novelWords`, `notesWords`) by
roughly one percent.

Measured against the sample project written by novelWriter 26.2.3
(format 1.6): computed novel words 5480 vs recorded 5561 (−1.5%, mostly
heading words), computed notes 562 vs recorded 601 (−6.5%; the gap is
almost exactly the archived note this server excludes by default — with
Archive included the computed total is 602). The reports therefore return both the computed and
the recorded numbers side by side; use the computed numbers for internal
consistency (they match the outline entry counts) and the recorded
numbers when comparing against novelWriter's own displays.

Definitions used by the analysis tools:

- **Novel prose** = documents with layout DOCUMENT under NOVEL roots,
  including heading-less documents (e.g. an untitled preface) whose text
  the outline does not list; the report's `unsectioned_novel_words`
  quantifies that gap.
- **Notes** = every other counted file (all NOTE layouts plus TEMPLATE
  files). Trash is never counted; Archive only when
  `NW_MCP_INCLUDE_ARCHIVE=1`.
- **No keyword inheritance**: a heading's POV is its own `@pov` only,
  matching the tag index; headings with prose but no own POV are listed,
  not guessed.
