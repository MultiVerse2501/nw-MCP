"""Phase 4 write tools: edits, guards, backups, verification, restore.

Every test runs against a synthetic project in a temp folder; the safety
contract (lock refusal, backup, byte-level containment, restore on
verification failure) is exercised directly.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.domain.outline import build_outline
from nw_mcp.domain.tags import find_scenes
from nw_mcp.mcp_layer import write_tools
from nw_mcp.storage.project import Project

NOVEL_ROOT = "aaaaaaaaaa001"
CHAPTER = "bbbbbbbbbb002"
TWO_SCENES = "cccccccccc003"
CHARACTER_ROOT = "dddddddddd004"
EMPTY_NOTE = "ffffffffff006"
MISSING_FILE = "eeeeeeeeee005"

CHAPTER_MD = """\
+++
name = "Chapter One"
parent = "aaaaaaaaaa001"
handle = "bbbbbbbbbb002"
class = "NOVEL"
layout = "DOCUMENT"
textHash = "abc123"
createdDate = "Unknown"
updatedDate = "2026-01-01 00:00:00"
+++
## Chapter One

@pov: Jane
@char: John

%Synopsis: The first chapter.

Chapter body text with a few words here.
"""

TWO_SCENES_MD = """\
## Scene A

@char: John

Scene A body.

## Scene B

@char: John
@char: Jane

Scene B body.
"""

EMPTY_NOTE_MD = """\
# Empty Note

@tag: Empty
"""

WRITE_XML = """\
<?xml version='1.0' encoding='utf-8'?>
<novelWriterXML appVersion="26.2.3" hexVersion="0x260203f0" fileVersion="1.6" fileRevision="0" timeStamp="2026-01-01 00:00:00">
  <project id="11111111-1111-1111-1111-111111111111" saveCount="3" autoCount="1" editTime="60" indexRevision="5">
    <name>Write Project</name>
    <author>Tester</author>
  </project>
  <settings>
    <doBackup>yes</doBackup>
    <status>
      <entry key="sf12341" count="1" color="#969896" shape="STAR">New</entry>
    </status>
    <importance>
      <entry key="ia857f0" count="2" color="faded" shape="STAR">None</entry>
    </importance>
    <autoReplace></autoReplace>
    <projectTarget date="None" last="0" mode="words">15000</projectTarget>
    <dailyTarget auto="no" last="0" date="2026-01-01">1000</dailyTarget>
    <targetSkipRoots></targetSkipRoots>
  </settings>
  <content items="6" novelWords="20" notesWords="2" novelChars="120" notesChars="12">
    <item handle="aaaaaaaaaa001" parent="None" root="aaaaaaaaaa001" order="0" type="ROOT" class="NOVEL">
      <meta expanded="yes" />
      <name status="sf12341" import="ia857f0">Novel</name>
    </item>
    <item handle="bbbbbbbbbb002" parent="aaaaaaaaaa001" root="aaaaaaaaaa001" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H2" wordCount="10" />
      <name status="sf12341" import="ia857f0">Chapter One</name>
    </item>
    <item handle="cccccccccc003" parent="aaaaaaaaaa001" root="aaaaaaaaaa001" order="1" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H3" wordCount="8" />
      <name status="sf12341" import="ia857f0">Two Scenes</name>
    </item>
    <item handle="dddddddddd004" parent="None" root="dddddddddd004" order="2" type="ROOT" class="CHARACTER">
      <meta expanded="yes" />
      <name>Characters</name>
    </item>
    <item handle="ffffffffff006" parent="dddddddddd004" root="dddddddddd004" order="0" type="FILE" class="CHARACTER" layout="NOTE">
      <meta heading="H1" wordCount="2" />
      <name>Empty Note</name>
    </item>
    <item handle="eeeeeeeeee005" parent="aaaaaaaaaa001" root="aaaaaaaaaa001" order="2" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H3" wordCount="0" />
      <name status="sf12341" import="ia857f0">Missing File</name>
    </item>
  </content>
</novelWriterXML>
"""


@pytest.fixture()
def write_project_path(make_project) -> Path:
    """Synthetic write-target project with its content files on disk."""
    path = make_project(WRITE_XML)
    content = path / "content"
    (content / f"{CHAPTER}.md").write_bytes(CHAPTER_MD.encode("utf-8"))
    (content / f"{TWO_SCENES}.md").write_bytes(TWO_SCENES_MD.encode("utf-8"))
    (content / f"{EMPTY_NOTE}.md").write_bytes(EMPTY_NOTE_MD.encode("utf-8"))
    return path


@pytest.fixture()
def write_config(write_project_path) -> Config:
    return Config(project_path=write_project_path, allow_write=True)


def _doc_bytes(project_path: Path, handle: str) -> bytes:
    return (project_path / "content" / f"{handle}.md").read_bytes()


def _line_diff(old: bytes, new: bytes) -> tuple[list[str], list[str]]:
    """Removed and added lines (with endings) between the two file versions."""
    old_lines = old.decode("utf-8").splitlines(keepends=True)
    new_lines = new.decode("utf-8").splitlines(keepends=True)
    import difflib

    diff = list(difflib.ndiff(old_lines, new_lines))
    removed = [line[2:] for line in diff if line.startswith("- ")]
    added = [line[2:] for line in diff if line.startswith("+ ")]
    return removed, added


# --- gating ------------------------------------------------------------------------


def test_writes_disabled_without_opt_in(write_project_path) -> None:
    config = Config(project_path=write_project_path)
    assert "error" in write_tools.update_synopsis(config, CHAPTER, "x")
    assert "error" in write_tools.update_metadata(config, CHAPTER, "char", ["x"])


# --- update_synopsis ----------------------------------------------------------------


def test_update_synopsis_replaces_line_only(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, CHAPTER)
    result = write_tools.update_synopsis(write_config, CHAPTER, "A brand new synopsis.")
    assert "error" not in result
    assert result["section"] == {"level": 2, "title": "Chapter One", "marker": False}
    assert result["index_rebuilt"] is False and "F9" in result["note"]

    removed, added = _line_diff(old, _doc_bytes(write_project_path, CHAPTER))
    assert removed == ["%Synopsis: The first chapter.\n"]
    assert added == ["%Synopsis: A brand new synopsis.\n"]


def test_update_synopsis_inserts_into_prose_free_section(write_config, write_project_path) -> None:
    result = write_tools.update_synopsis(write_config, EMPTY_NOTE, "An empty note.")
    assert "error" not in result
    text = (write_project_path / "content" / f"{EMPTY_NOTE}.md").read_text(encoding="utf-8")
    assert "# Empty Note\n\n@tag: Empty\n%Synopsis: An empty note.\n" in text


def test_update_synopsis_refuses_prose_section_without_line(write_config) -> None:
    result = write_tools.update_synopsis(write_config, TWO_SCENES, "x", heading="Scene A")
    assert "error" in result and "%Synopsis" in result["error"]


def test_update_synopsis_heading_resolution(write_config) -> None:
    # Multi-section document without 'heading' -> refuse, list the options.
    result = write_tools.update_synopsis(write_config, TWO_SCENES, "x")
    assert "error" in result and "Scene A" in result["error"] and "Scene B" in result["error"]
    # Unique substring works; ambiguous substring refuses.
    ok = write_tools.update_metadata(
        write_config, TWO_SCENES, "location", ["Earth"], heading="scene a"
    )
    assert "error" not in ok and ok["section"]["title"] == "Scene A"
    bad = write_tools.update_synopsis(write_config, TWO_SCENES, "x", heading="Scene")
    assert "error" in bad and "more specific" in bad["error"]


def test_update_synopsis_preserves_crlf_and_prefix(write_project_path) -> None:
    doc = write_project_path / "content" / f"{CHAPTER}.md"
    doc.write_bytes(CHAPTER_MD.replace("\n", "\r\n").encode("utf-8"))
    config = Config(project_path=write_project_path, allow_write=True)
    result = write_tools.update_synopsis(config, CHAPTER, "CRLF kept.")
    assert "error" not in result
    data = doc.read_bytes()
    assert data.count(b"\r\n") == CHAPTER_MD.count("\n")  # every line still CRLF
    assert b"%Synopsis: CRLF kept.\r\n" in data
    assert data.startswith(CHAPTER_MD.replace("\n", "\r\n").encode("utf-8")[:120])


def test_update_synopsis_no_temp_files_left(write_config, write_project_path) -> None:
    write_tools.update_synopsis(write_config, CHAPTER, "Clean.")
    leftovers = list((write_project_path / "content").glob(".*tmp*"))
    assert leftovers == []


# --- update_metadata ----------------------------------------------------------------


def test_update_metadata_replace(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, CHAPTER)
    result = write_tools.update_metadata(write_config, CHAPTER, "char", ["Jane", "Bob"])
    assert "error" not in result
    assert result["keyword"] == "@char" and result["mode"] == "replace"
    removed, added = _line_diff(old, _doc_bytes(write_project_path, CHAPTER))
    assert removed == ["@char: John\n"]
    assert added == ["@char: Jane, Bob\n"]


def test_update_metadata_add_appends_and_creates(write_config, write_project_path) -> None:
    result = write_tools.update_metadata(write_config, CHAPTER, "char", ["Bob"], mode="add")
    assert "error" not in result
    assert "@char: John, Bob\n" in (write_project_path / "content" / f"{CHAPTER}.md").read_text(
        encoding="utf-8"
    )

    # No existing line -> created after the heading's keyword block.
    result = write_tools.update_metadata(
        write_config, TWO_SCENES, "location", ["Earth"], heading="Scene A"
    )
    assert "error" not in result
    text = (write_project_path / "content" / f"{TWO_SCENES}.md").read_text(encoding="utf-8")
    assert "## Scene A\n\n@char: John\n@location: Earth\n" in text


def test_update_metadata_replace_collapses_duplicates(write_config, write_project_path) -> None:
    result = write_tools.update_metadata(
        write_config, TWO_SCENES, "char", ["Jane"], heading="Scene B"
    )
    assert "error" not in result
    scene_b = (
        (write_project_path / "content" / f"{TWO_SCENES}.md")
        .read_text(encoding="utf-8")
        .split("## Scene B")[1]
    )
    assert scene_b.count("@char:") == 1 and "@char: Jane\n" in scene_b


def test_update_metadata_remove(write_config, write_project_path) -> None:
    result = write_tools.update_metadata(
        write_config, TWO_SCENES, "char", [], mode="remove", heading="Scene B"
    )
    assert "error" not in result
    text = (write_project_path / "content" / f"{TWO_SCENES}.md").read_text(encoding="utf-8")
    assert "## Scene B" in text and "@char" not in text.split("## Scene B")[1]

    none_there = write_tools.update_metadata(
        write_config, TWO_SCENES, "plot", [], mode="remove", heading="Scene B"
    )
    assert "error" in none_there
    with_values = write_tools.update_metadata(
        write_config, TWO_SCENES, "char", ["X"], mode="remove", heading="Scene B"
    )
    assert "error" in with_values and "no values" in with_values["error"]


def test_update_metadata_keyword_allow_list(write_config) -> None:
    tag = write_tools.update_metadata(write_config, CHAPTER, "tag", ["New"])
    assert "error" in tag and "novelWriter" in tag["error"]
    unknown = write_tools.update_metadata(write_config, CHAPTER, "bogus", ["New"])
    assert "error" in unknown and "@pov" in unknown["error"]  # lists the allowed set
    at_form = write_tools.update_metadata(write_config, CHAPTER, "@char", ["Jane"])
    assert "error" not in at_form  # leading '@' accepted


def test_update_metadata_value_invariants(write_config) -> None:
    comma = write_tools.update_metadata(write_config, CHAPTER, "char", ["Smith, John"])
    assert "error" in comma and "commas" in comma["error"]
    meta_line = write_tools.update_metadata(write_config, CHAPTER, "char", ["@char: x"])
    assert "error" in meta_line
    empty = write_tools.update_metadata(write_config, CHAPTER, "char", [])
    assert "error" in empty
    newline = write_tools.update_synopsis(write_config, CHAPTER, "two\nlines")
    assert "error" in newline and "single line" in newline["error"]


def test_update_metadata_invalid_mode(write_config) -> None:
    result = write_tools.update_metadata(write_config, CHAPTER, "char", ["x"], mode="upsert")
    assert "error" in result and "replace" in result["error"]


# --- safety contract -----------------------------------------------------------------


def test_refuses_locked_project(write_project_path) -> None:
    (write_project_path / "nwProject.lock").write_bytes(b"")
    config = Config(project_path=write_project_path, allow_write=True)
    result = write_tools.update_synopsis(config, CHAPTER, "x")
    assert "error" in result and "nwProject.lock" in result["error"]
    assert _doc_bytes(write_project_path, CHAPTER) == CHAPTER_MD.encode("utf-8")


def test_refuses_invalid_and_missing_handles(write_config) -> None:
    assert "error" in write_tools.update_synopsis(write_config, "nothex", "x")
    assert "error" in write_tools.update_synopsis(write_config, "fffffffffffff", "x")


def test_refuses_missing_document_file(write_config) -> None:
    result = write_tools.update_synopsis(write_config, MISSING_FILE, "x")
    assert "error" in result and "no file on disk" in result["error"]


def test_backup_holds_original_bytes(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, CHAPTER)
    result = write_tools.update_synopsis(write_config, CHAPTER, "Backed up.")
    backup = Path(result["backup"])
    assert backup.is_file()
    assert backup.read_bytes() == old
    assert backup.parent.parent.name == ".mcp-backups"


def test_restore_on_verification_failure(write_config, write_project_path, monkeypatch) -> None:
    """If the written file fails verification, the backup is restored."""
    original = _doc_bytes(write_project_path, CHAPTER)

    def corrupt_write(path: Path, text: str) -> None:
        # Simulate a buggy edit: drop the last line (breaks prose invariant).
        lines = text.splitlines(keepends=True)
        write_tools._atomic_write_bytes(path, "".join(lines[:-1]).encode("utf-8"))

    monkeypatch.setattr(write_tools, "_atomic_write", corrupt_write)
    result = write_tools.update_synopsis(write_config, CHAPTER, "Should be rolled back.")
    assert "error" in result and "restored" in result["error"]
    assert _doc_bytes(write_project_path, CHAPTER) == original
    assert write_project_path.name is not None  # project intact; no leftovers
    assert list((write_project_path / "content").glob(".*tmp*")) == []


# --- round-trip through the read/analysis layers --------------------------------------


def test_round_trip_through_domain(write_config, write_project_path) -> None:
    write_tools.update_synopsis(write_config, CHAPTER, "Round trip synopsis.")
    write_tools.update_metadata(write_config, TWO_SCENES, "char", ["Bob"], heading="Scene A")

    project = Project(write_project_path)
    outline = {entry.title: entry for entry in build_outline(project)}
    assert outline["Chapter One"].synopsis == "Round trip synopsis."

    scenes = find_scenes(project, {"char": "Bob"})
    assert any(entry.title == "Scene A" for entry in scenes)


def test_newline_and_empty_inputs(write_config) -> None:
    assert "error" in write_tools.update_synopsis(write_config, CHAPTER, "   ")
    assert "error" in write_tools.update_metadata(write_config, CHAPTER, "   ", ["x"])


# --- Phase 5: append_to_document ------------------------------------------------------

MULTI_PARA_MD = """\
## Only

Alpha line.

Beta line.
"""


def test_phase5_disabled_without_opt_in(write_project_path) -> None:
    config = Config(project_path=write_project_path)
    assert "error" in write_tools.append_to_document(config, TWO_SCENES, "x")
    assert "error" in write_tools.replace_document_text(config, TWO_SCENES, "a", "b")
    assert "error" in write_tools.create_document(config, NOVEL_ROOT, "x")


def test_append_targets_last_section_by_default(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, TWO_SCENES)
    result = write_tools.append_to_document(write_config, TWO_SCENES, "A new final line.")
    assert "error" not in result
    assert result["section"]["title"] == "Scene B"
    assert result["appended_lines"] == 1
    removed, added = _line_diff(old, _doc_bytes(write_project_path, TWO_SCENES))
    assert removed == []
    assert added == ["\n", "A new final line.\n"]  # blank separator starts a new paragraph


def test_append_with_heading_selector(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, TWO_SCENES)
    result = write_tools.append_to_document(
        write_config, TWO_SCENES, "Extra beat.", heading="Scene A"
    )
    assert "error" not in result
    assert result["section"]["title"] == "Scene A"
    removed, added = _line_diff(old, _doc_bytes(write_project_path, TWO_SCENES))
    assert removed == []
    # the section span already ends with novelWriter's trailing blank line,
    # so the appended text starts a new paragraph with no extra separator
    assert added == ["Extra beat.\n"]


def test_append_after_blank_tail_needs_no_separator(write_project_path) -> None:
    path = write_project_path
    (path / "content" / f"{TWO_SCENES}.md").write_bytes(b"## Only\n\nBody.\n\n")
    config = Config(project_path=path, allow_write=True)
    result = write_tools.append_to_document(config, TWO_SCENES, "Appended.")
    assert "error" not in result
    assert _doc_bytes(path, TWO_SCENES) == b"## Only\n\nBody.\n\nAppended.\n"


def test_append_keeps_interior_paragraph_breaks(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, TWO_SCENES)
    result = write_tools.append_to_document(
        write_config, TWO_SCENES, "First appended paragraph.\n\nSecond appended paragraph."
    )
    assert "error" not in result
    removed, added = _line_diff(old, _doc_bytes(write_project_path, TWO_SCENES))
    assert removed == []
    assert added == [
        "\n",
        "First appended paragraph.\n",
        "\n",
        "Second appended paragraph.\n",
    ]


def test_append_refuses_non_prose_lines(write_config) -> None:
    for text in ("@char: Bob", "%Synopsis: x", "## New Heading", "Plain line\n@char: Bob"):
        result = write_tools.append_to_document(write_config, TWO_SCENES, text)
        assert "error" in result and "prose only" in result["error"], text


def test_append_refuses_eof_without_newline(write_project_path) -> None:
    path = write_project_path
    (path / "content" / f"{TWO_SCENES}.md").write_text(
        "## Only\n\nBody without final newline.", encoding="utf-8"
    )
    config = Config(project_path=path, allow_write=True)
    result = write_tools.append_to_document(config, TWO_SCENES, "Appended.")
    assert "error" in result and "no newline" in result["error"]


def test_append_preserves_crlf_and_other_sections(write_project_path) -> None:
    path = write_project_path
    crlf = MULTI_PARA_MD.replace("\n", "\r\n").encode("utf-8")
    (path / "content" / f"{TWO_SCENES}.md").write_bytes(crlf)
    config = Config(project_path=path, allow_write=True)
    result = write_tools.append_to_document(config, TWO_SCENES, "The end.")
    assert "error" not in result
    data = path / "content" / f"{TWO_SCENES}.md"
    new_bytes = data.read_bytes()
    assert new_bytes.count(b"\r\n") == new_bytes.count(b"\n")  # every ending CRLF
    assert new_bytes.startswith(crlf[:40])  # existing lines untouched
    assert b"The end." in new_bytes


def test_append_invalid_heading_selector(write_config) -> None:
    result = write_tools.append_to_document(write_config, TWO_SCENES, "x", heading="Nope")
    assert "error" in result and "No section matching" in result["error"]


def test_append_no_temp_files_left(write_config, write_project_path) -> None:
    write_tools.append_to_document(write_config, TWO_SCENES, "Clean append.")
    assert list((write_project_path / "content").glob(".*tmp*")) == []


def test_append_visible_to_read_layers(write_config, write_project_path) -> None:
    write_tools.append_to_document(
        write_config, TWO_SCENES, "A appended final line.", heading="Scene A"
    )
    from nw_mcp.storage.documents import parse_document, section_text

    doc = parse_document(write_project_path / "content" / f"{TWO_SCENES}.md", TWO_SCENES)
    assert "A appended final line." in section_text(doc, 0)
    assert "Scene B body." in section_text(doc, 1)


# --- Phase 5: replace_document_text ---------------------------------------------------


def test_replace_single_occurrence(write_config, write_project_path) -> None:
    old = _doc_bytes(write_project_path, TWO_SCENES)
    result = write_tools.replace_document_text(
        write_config, TWO_SCENES, "Scene A body.", "Scene Alpha body, extended."
    )
    assert "error" not in result
    assert result["sections"] == ["Scene A"]
    removed, added = _line_diff(old, _doc_bytes(write_project_path, TWO_SCENES))
    assert removed == ["Scene A body.\n"]
    assert added == ["Scene Alpha body, extended.\n"]


def test_replace_requires_unique_match(write_config) -> None:
    result = write_tools.replace_document_text(write_config, TWO_SCENES, "body.", "x")
    assert "error" in result and "unique" in result["error"]
    result = write_tools.replace_document_text(write_config, TWO_SCENES, "Nowhere at all.", "x")
    assert "error" in result and "no match" in result["error"]


def test_replace_refuses_heading_metadata_and_front_matter(write_config) -> None:
    heading = write_tools.replace_document_text(write_config, TWO_SCENES, "## Scene A", "x")
    assert "error" in heading and "## Scene A" in heading["error"]
    metadata = write_tools.replace_document_text(write_config, CHAPTER, "@char: John", "@char: Bob")
    assert "error" in metadata and "@char: John" in metadata["error"]
    comment = write_tools.replace_document_text(
        write_config, CHAPTER, "%Synopsis: The first chapter.", "%Synopsis: x"
    )
    assert "error" in comment and "%Synopsis" in comment["error"]
    front_matter = write_tools.replace_document_text(
        write_config, CHAPTER, 'name = "Chapter One"', "Other"
    )
    assert "error" in front_matter and "no match" in front_matter["error"]


def test_replace_refuses_introduced_metadata_lines(write_config) -> None:
    result = write_tools.replace_document_text(
        write_config, TWO_SCENES, "Scene A body.", "New prose\n@char: Eve"
    )
    assert "error" in result and "introduces" in result["error"]


def test_replace_identical_arguments(write_config) -> None:
    result = write_tools.replace_document_text(write_config, TWO_SCENES, "Same.", "Same.")
    assert "error" in result and "identical" in result["error"]


def test_replace_multiline_prose(write_project_path) -> None:
    path = write_project_path
    (path / "content" / f"{TWO_SCENES}.md").write_bytes(MULTI_PARA_MD.encode("utf-8"))
    config = Config(project_path=path, allow_write=True)
    result = write_tools.replace_document_text(
        config, TWO_SCENES, "Alpha line.\n\nBeta line.", "One merged paragraph."
    )
    assert "error" not in result
    assert _doc_bytes(path, TWO_SCENES) == b"## Only\n\nOne merged paragraph.\n"


def test_replace_matches_crlf_files(write_project_path) -> None:
    path = write_project_path
    (path / "content" / f"{TWO_SCENES}.md").write_bytes(
        MULTI_PARA_MD.replace("\n", "\r\n").encode("utf-8")
    )
    config = Config(project_path=path, allow_write=True)
    result = write_tools.replace_document_text(
        config, TWO_SCENES, "Alpha line.\n\nBeta line.", "Gamma line.\n\nDelta line."
    )
    assert "error" not in result
    new_bytes = _doc_bytes(path, TWO_SCENES)
    expected = (
        MULTI_PARA_MD.replace("Alpha line.\n\nBeta line.", "Gamma line.\n\nDelta line.")
        .replace("\n", "\r\n")
        .encode("utf-8")
    )
    assert new_bytes == expected


def test_replace_leaves_metadata_and_structure_untouched(write_config, write_project_path) -> None:
    write_tools.replace_document_text(
        write_config, CHAPTER, "Chapter body text with a few words here.", "Rewritten prose."
    )
    from nw_mcp.storage.documents import parse_document

    doc = parse_document(write_project_path / "content" / f"{CHAPTER}.md", CHAPTER)
    assert doc.sections[0].keywords == {"pov": ("Jane",), "char": ("John",)}
    assert doc.sections[0].comments[0].text == "The first chapter."
    assert doc.sections[0].heading.title == "Chapter One"


def test_replace_rollback_on_verification_failure(
    write_config, write_project_path, monkeypatch
) -> None:
    original = _doc_bytes(write_project_path, TWO_SCENES)

    real_atomic = write_tools._atomic_write_bytes
    calls = {"n": 0}

    def corrupt(path: Path, data: bytes) -> None:
        # wreck prose OUTSIDE the replaced region, in the tool's own write
        # only; the later restore (second call) must land intact
        calls["n"] += 1
        if calls["n"] == 1:
            data = data.replace(b"Scene B body.", b"Scene B body WRECKED.")
        real_atomic(path, data)

    monkeypatch.setattr(write_tools, "_atomic_write_bytes", corrupt)
    result = write_tools.replace_document_text(
        write_config, TWO_SCENES, "Scene A body.", "Scene A body, rewritten."
    )
    assert "error" in result and "restored" in result["error"]
    assert _doc_bytes(write_project_path, TWO_SCENES) == original
    assert list((write_project_path / "content").glob(".*tmp*")) == []


# --- Phase 5: create_document ---------------------------------------------------------

TRASH_XML = WRITE_XML.replace(
    "</content>",
    '    <item handle="9999999999999" parent="None" root="9999999999999" order="3" '
    'type="ROOT" class="TRASH">\n      <meta expanded="yes" />\n      '
    '<name status="sf12341" import="ia857f0">Trash</name>\n    </item>\n  </content>',
).replace('items="6"', 'items="7"')


def test_create_scene_under_chapter(write_config, write_project_path) -> None:
    old = (write_project_path / "nwProject.nwx").read_bytes()
    result = write_tools.create_document(
        write_config, CHAPTER, "Scene Nine", layout="DOCUMENT", text="It begins."
    )
    assert "error" not in result
    handle = result["handle"]
    assert len(handle) == 13 and all(c in "0123456789abcdef" for c in handle)
    assert result["heading"]["level"] == 3  # chapter is H2 -> scene H3
    assert result["class"] == "NOVEL" and result["layout"] == "DOCUMENT"

    nwx_new = (write_project_path / "nwProject.nwx").read_bytes()
    removed, added = _line_diff(old, nwx_new)
    assert len(removed) == 1 and removed[0].startswith('  <content items="6"')
    assert len(added) == 5 and added[0].startswith('  <content items="7"')
    joined = "".join(added)
    assert f'<item handle="{handle}" parent="{CHAPTER}"' in joined
    assert ">Scene Nine</name>" in joined and 'layout="DOCUMENT"' in joined

    from nw_mcp.storage.documents import parse_document

    doc = parse_document(write_project_path / "content" / f"{handle}.md", handle)
    assert doc.front_matter is not None
    assert doc.front_matter.name == "Scene Nine"
    assert doc.front_matter.parent == CHAPTER
    assert doc.sections[0].heading.title == "Scene Nine"
    assert doc.body_lines == ("### Scene Nine", "", "It begins.")
    body = "### Scene Nine\n\nIt begins.\n"
    assert doc.front_matter.text_hash == hashlib.sha1(body.encode("utf-8")).hexdigest()

    project = Project(write_project_path)
    item = project.item(handle)
    assert item.parent == CHAPTER and item.item_class == "NOVEL" and item.active is True


def test_create_note_defaults_and_lowercase_layout(write_config, write_project_path) -> None:
    result = write_tools.create_document(write_config, CHARACTER_ROOT, "New Note", layout="note")
    assert "error" not in result
    assert result["layout"] == "NOTE" and result["class"] == "CHARACTER"
    assert result["heading"]["level"] == 1  # ROOT parent -> H1
    project = Project(write_project_path)
    assert project.item(result["handle"]).layout == "NOTE"


def test_create_inserts_after_last_descendant(write_config, write_project_path) -> None:
    result = write_tools.create_document(write_config, NOVEL_ROOT, "Another Chapter")
    assert "error" not in result
    items = Project(write_project_path).items()
    handles = [item.handle for item in items]
    # the novel root's last descendant is the physically last item (Missing
    # File), so the new block lands at the very end of <content>
    assert handles.index(result["handle"]) == len(handles) - 1
    assert items[-1].order == 3  # after Missing File (order 2)


def test_create_argument_validation(write_config) -> None:
    assert "error" in write_tools.create_document(write_config, CHAPTER, "")
    assert "error" in write_tools.create_document(write_config, CHAPTER, "Two\nlines")
    assert "error" in write_tools.create_document(write_config, CHAPTER, 'Has "quotes"')
    assert "error" in write_tools.create_document(write_config, CHAPTER, "Back\\slash")
    assert "error" in write_tools.create_document(write_config, CHAPTER, "Tab\there")
    assert "error" in write_tools.create_document(write_config, CHAPTER, "Fine", layout="novel")
    assert "error" in write_tools.create_document(write_config, CHAPTER, "Fine", text="@char: Bob")
    assert "error" in write_tools.create_document(write_config, "0000000000000", "Fine")


def test_create_refuses_trash_parent(make_project) -> None:
    path = make_project(TRASH_XML)
    config = Config(project_path=path, allow_write=True)
    result = write_tools.create_document(config, "9999999999999", "Junk", layout="NOTE")
    assert "error" in result and "Trash" in result["error"]


def test_create_refuses_locked_project_and_leaves_no_trace(make_project) -> None:
    path = make_project(TRASH_XML, docs={TWO_SCENES: MULTI_PARA_MD}, lock=True)
    content_before = sorted(p.name for p in (path / "content").iterdir())
    config = Config(project_path=path, allow_write=True)
    result = write_tools.create_document(config, NOVEL_ROOT, "Locked Doc", layout="DOCUMENT")
    assert "error" in result and "nwProject.lock" in result["error"]
    assert not (path / ".mcp-backups").exists()
    assert sorted(p.name for p in (path / "content").iterdir()) == content_before


def test_create_handle_collision_safe(write_config, write_project_path, monkeypatch) -> None:
    calls = iter(["bbbbbbbbbb002ab", "fffffffffffffa"])

    def fake_token_hex(size: int) -> str:
        assert size == 7
        return next(calls)

    monkeypatch.setattr(write_tools.secrets, "token_hex", fake_token_hex)
    result = write_tools.create_document(write_config, CHAPTER, "Second Try")
    assert "error" not in result
    assert result["handle"] == "fffffffffffff"


def test_create_preserves_crlf_nwx(make_project) -> None:
    path = make_project(WRITE_XML.replace("\n", "\r\n"))
    config = Config(project_path=path, allow_write=True)
    result = write_tools.create_document(config, CHAPTER, "CRLF Scene")
    assert "error" not in result
    data = (path / "nwProject.nwx").read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n")  # every ending still CRLF


def test_create_rollback_on_verification_failure(
    write_config, write_project_path, monkeypatch
) -> None:
    nwx_path = write_project_path / "nwProject.nwx"
    old_nwx = nwx_path.read_bytes()
    content_before = sorted(p.name for p in (write_project_path / "content").iterdir())

    def flaky_parse(path: Path):
        # the only call through write_tools.parse_project_file is the
        # verification re-parse (the tree layers import their own)
        raise write_tools.WriteError("simulated parse failure")

    monkeypatch.setattr(write_tools, "parse_project_file", flaky_parse)
    result = write_tools.create_document(write_config, CHAPTER, "Doomed Doc")
    assert "error" in result and "removed" in result["error"]
    assert nwx_path.read_bytes() == old_nwx
    assert sorted(p.name for p in (write_project_path / "content").iterdir()) == content_before


def test_create_round_trip_through_read_layers(write_config, write_project_path) -> None:
    write_tools.create_document(
        write_config, CHAPTER, "Scene Ten", layout="DOCUMENT", text="Ten words of prose."
    )
    from nw_mcp.domain.outline import build_outline

    project = Project(write_project_path)
    titles = [entry.title for entry in build_outline(project)]
    assert "Scene Ten" in titles
