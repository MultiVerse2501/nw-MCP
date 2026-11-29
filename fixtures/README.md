# Test fixtures

Fixture projects for the parser and tool tests, following the project plan
(section 8): small sample projects created **by hand in novelWriter**, covering
different format versions, nested folders, Trash and Archive, all tag types
(`@char`, `@location`, `@plot`, `@object`, `@entity`, `@time`, ...) and edge
cases.

Rules:

- Create fixtures in novelWriter itself and commit the project folder as-is.
  The point is to capture exactly what novelWriter writes -- do not generate
  format-edge fixtures with scripts.
- `.nwx` / `.md` / `.nwd` / `.lock` files are marked `-text` in
  `.gitattributes` so git never rewrites their bytes or line endings.
- Name fixture folders descriptively (`minimal-project/`, `multi-part-novel/`,
  `with-trash-and-archive/`, ...) and list them here as they are added.

Suggested starting set (Phase 0):

- [ ] minimal project: one chapter, one scene, one character tag
- [ ] multi-part novel: POV / location / plot / time tags, statuses, notes
- [ ] project with Trash and Archive items
- [ ] empty project

Until these exist, integration tests target a real novelWriter-written
project on the local machine — by default a format-1.6 project named
`Sample Project` in novelWriter's default project folder (`~/nw/`),
overridable with the `NW_MCP_TEST_PROJECT` environment variable (skipped
when the folder is absent).
