"""Tests for novel outline construction (domain.outline)."""

from __future__ import annotations

import pytest

from nw_mcp.domain.outline import build_outline
from nw_mcp.storage.project import Project

OUTLINE_XML = """\
<?xml version='1.0' encoding='utf-8'?>
<novelWriterXML fileVersion="1.6">
  <project id="11111111-1111-1111-1111-111111111111"><name>Outline Test</name></project>
  <content items="7" novelWords="0">
    <item handle="aaaaaaaaaa111" parent="None" root="aaaaaaaaaa111" order="0" type="ROOT" class="NOVEL">
      <meta expanded="yes" />
      <name>Novel</name>
    </item>
    <item handle="bbbbbbbbbb222" parent="aaaaaaaaaa111" root="aaaaaaaaaa111" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H2" />
      <name active="yes">Chapter One</name>
    </item>
    <item handle="cccccccccc333" parent="bbbbbbbbbb222" root="aaaaaaaaaa111" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H3" />
      <name active="yes">Scene One</name>
    </item>
    <item handle="eeeeeeeeee555" parent="aaaaaaaaaa111" root="aaaaaaaaaa111" order="1" type="FILE" class="NOVEL" layout="NOTE">
      <meta heading="H1" />
      <name active="yes">A Note on Structure</name>
    </item>
    <item handle="1111111111111" parent="None" root="1111111111111" order="1" type="ROOT" class="ARCHIVE">
      <meta expanded="no" />
      <name>Archive</name>
    </item>
    <item handle="2222222222222" parent="1111111111111" root="1111111111111" order="0" type="FILE" class="ARCHIVE" layout="DOCUMENT">
      <meta heading="H3" />
      <name active="yes">Old File</name>
    </item>
    <item handle="dddddddddd444" parent="None" root="dddddddddd444" order="2" type="ROOT" class="TRASH">
      <meta expanded="no" />
      <name>Trash</name>
    </item>
  </content>
</novelWriterXML>
"""

CHAPTER_MD = """\
## Chapter One

@pov: Jane
@char: John, Jane

%Synopsis: The first chapter.

Chapter body with several words.
"""

SCENE_MD = """\
### Scene One

@tag: Scene1
@location: Earth

%Short: A scene.

Scene body.
"""

ARCHIVE_MD = "### Old File\n\n%Synopsis: Archived.\n\nOld text.\n"
NOTE_MD = "# A Note on Structure\n\nNote text.\n"
TRASH_MD = "### Delete Me!\n\nTrash text.\n"


@pytest.fixture()
def outline_project(make_project) -> Project:
    path = make_project(
        OUTLINE_XML,
        docs={
            "bbbbbbbbbb222": CHAPTER_MD,
            "cccccccccc333": SCENE_MD,
            "2222222222222": ARCHIVE_MD,
            "eeeeeeeeee555": NOTE_MD,
            "dddddddddd444": TRASH_MD,
        },
    )
    return Project(path)


def test_outline_order_and_levels(outline_project: Project) -> None:
    entries = build_outline(outline_project)

    assert [(e.title, e.level) for e in entries] == [
        ("Chapter One", 2),
        ("Scene One", 3),
    ]
    assert entries[0].root_label == "Novel"
    assert entries[0].label == "Chapter One"
    assert entries[0].handle == "bbbbbbbbbb222"


def test_outline_excludes_notes_archive_trash(outline_project: Project) -> None:
    titles = [e.title for e in build_outline(outline_project)]
    assert "A Note on Structure" not in titles  # layout NOTE
    assert "Old File" not in titles  # archive root, default off
    assert "Delete Me!" not in titles  # trash, never


def test_outline_includes_archive_when_asked(outline_project: Project) -> None:
    entries = build_outline(outline_project, include_archive=True)
    titles = [e.title for e in entries]
    assert "Old File" in titles
    assert "Delete Me!" not in titles


def test_outline_keywords_and_synopsis(outline_project: Project) -> None:
    entries = build_outline(outline_project)
    chapter, scene = entries

    assert chapter.keywords["pov"] == ("Jane",)
    assert chapter.keywords["char"] == ("John", "Jane")
    assert chapter.synopsis == "The first chapter."
    assert scene.keywords["location"] == ("Earth",)
    assert scene.synopsis == "A scene."  # %Short fallback


def test_outline_word_counts_exclude_metadata(outline_project: Project) -> None:
    chapter = build_outline(outline_project)[0]
    # "Chapter body with several words." -> 5 words; heading excluded
    assert chapter.word_count == 5
    assert chapter.char_count == len("Chapter body with several words.")


def test_level_filter_via_tool_param(outline_project: Project) -> None:
    entries = build_outline(outline_project)
    scenes_only = [e for e in entries if e.level == 3]
    assert [e.title for e in scenes_only] == ["Scene One"]
