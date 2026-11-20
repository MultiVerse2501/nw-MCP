"""Phase 4 write tools: edits, guards, backups, verification, restore.

Every test runs against a synthetic project in a temp folder; the safety
contract (lock refusal, backup, byte-level containment, restore on
verification failure) is exercised directly.
"""

from __future__ import annotations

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
    assert "@char: John, Bob\n" in (
        write_project_path / "content" / f"{CHAPTER}.md").read_text(encoding="utf-8")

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
    scene_b = (write_project_path / "content" / f"{TWO_SCENES}.md").read_text(
        encoding="utf-8"
    ).split("## Scene B")[1]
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
