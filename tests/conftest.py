"""Shared pytest fixtures and synthetic project helpers."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.constants import CONTENT_DIR_NAME, LOCK_FILE_NAME, PROJECT_FILE_NAME
from nw_mcp.storage.project import Project

SAMPLE_PROJECT_PATH = Path(r"C:\Users\takan\nw\Sample Project")

# A format-1.6 project exercising: labels, targets, root/class normalization
# (item c... has neither root nor class), active flags, Trash root.
MINIMAL_XML = """\
<?xml version='1.0' encoding='utf-8'?>
<novelWriterXML appVersion="26.2.3" hexVersion="0x260203f0" fileVersion="1.6" fileRevision="0" timeStamp="2026-01-01 00:00:00">
  <project id="11111111-1111-1111-1111-111111111111" saveCount="3" autoCount="1" editTime="60" indexRevision="5">
    <name>Test Project</name>
    <author>Tester</author>
  </project>
  <settings>
    <doBackup>yes</doBackup>
    <status>
      <entry key="sf12341" count="1" color="#969896" shape="STAR">New</entry>
      <entry key="s78ea90" count="0" color="green" shape="STAR">Finished</entry>
    </status>
    <importance>
      <entry key="ia857f0" count="2" color="faded" shape="STAR">None</entry>
    </importance>
    <autoReplace>
      <entry key="A">B</entry>
    </autoReplace>
    <projectTarget date="None" last="0" mode="words">15000</projectTarget>
    <dailyTarget auto="no" last="0" date="2026-01-01">1000</dailyTarget>
    <targetSkipRoots>
      <entry>aaaaaaaaaa111</entry>
    </targetSkipRoots>
  </settings>
  <content items="4" novelWords="100" notesWords="10" novelChars="600" notesChars="60">
    <item handle="aaaaaaaaaa111" parent="None" root="aaaaaaaaaa111" order="0" type="ROOT" class="NOVEL">
      <meta expanded="yes" />
      <name status="sf12341" import="ia857f0">Novel</name>
    </item>
    <item handle="bbbbbbbbbb222" parent="aaaaaaaaaa111" root="aaaaaaaaaa111" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta expanded="yes" heading="H2" charCount="50" wordCount="10" paraCount="1" cursorPos="0" />
      <name status="sf12341" import="ia857f0" active="yes">Chapter One</name>
    </item>
    <item handle="cccccccccc333" parent="bbbbbbbbbb222" order="0" type="FILE" layout="DOCUMENT">
      <meta heading="H3" wordCount="5" />
      <name active="no">Scene One</name>
    </item>
    <item handle="dddddddddd444" parent="None" root="dddddddddd444" order="1" type="ROOT" class="TRASH">
      <meta expanded="no" />
      <name status="sf12341">Trash</name>
    </item>
  </content>
</novelWriterXML>
"""

CHAPTER_ONE_MD = """\
+++
name = "Chapter One"
parent = "aaaaaaaaaa111"
handle = "bbbbbbbbbb222"
class = "NOVEL"
layout = "DOCUMENT"
textHash = "abc123"
createdDate = "Unknown"
updatedDate = "2026-01-01 00:00:00"
+++
## Chapter One

@pov: Jane
@char: John, Jane

%Synopsis: The first chapter.

Chapter body text with a few words here.
"""

SCENE_ONE_MD = """\
### Scene One

@tag: Scene1
@location: Earth

%Short: A scene.

Scene body.
"""


@pytest.fixture()
def config(tmp_path: Path) -> Config:
    """A config pointed at an empty temp folder (not a real project)."""
    return Config(project_path=tmp_path)


@pytest.fixture()
def project_dir(tmp_path: Path) -> Path:
    """A temp folder containing an (empty) nwProject.nwx."""
    (tmp_path / PROJECT_FILE_NAME).write_text("", encoding="utf-8")
    return tmp_path


MakeProject = Callable[[str, dict[str, str] | None, bool], Path]


@pytest.fixture()
def make_project(tmp_path: Path) -> MakeProject:
    """Write a synthetic project (nwx + content docs + optional lock) to tmp."""

    def _make(xml: str, docs: dict[str, str] | None = None, lock: bool = False) -> Path:
        (tmp_path / PROJECT_FILE_NAME).write_text(xml, encoding="utf-8")
        content = tmp_path / CONTENT_DIR_NAME
        content.mkdir(exist_ok=True)
        for handle, text in (docs or {}).items():
            (content / f"{handle}.md").write_text(text, encoding="utf-8")
        if lock:
            (tmp_path / LOCK_FILE_NAME).write_bytes(b"")
        return tmp_path

    return _make


@pytest.fixture()
def minimal_xml() -> str:
    """The synthetic format-1.6 project XML used across parser tests."""
    return MINIMAL_XML


@pytest.fixture()
def chapter_one_md() -> str:
    """A chapter document with front matter, keywords, and a synopsis."""
    return CHAPTER_ONE_MD


@pytest.fixture()
def scene_one_md() -> str:
    """A scene document without front matter."""
    return SCENE_ONE_MD


# --- Phase 2 tag-index project -------------------------------------------------
# Exercises: definitions in every root class (notes and novel documents),
# display names, note-to-note and novel-to-novel references, forward
# references, case-insensitivity, an undefined reference, a duplicate
# (case-variant) tag, and Archive/Trash scoping.

TAGS_XML = """\
<?xml version='1.0' encoding='utf-8'?>
<novelWriterXML appVersion="26.2.3" hexVersion="0x260203f0" fileVersion="1.6" fileRevision="0" timeStamp="2026-01-01 00:00:00">
  <project id="11111111-1111-1111-1111-111111111111" saveCount="3" autoCount="1" editTime="60" indexRevision="5">
    <name>Tag Project</name>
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
  <content items="13" novelWords="30" notesWords="40" novelChars="180" notesChars="240">
    <item handle="aaaaaaaaaa111" parent="None" root="aaaaaaaaaa111" order="0" type="ROOT" class="NOVEL">
      <meta expanded="yes" />
      <name status="sf12341" import="ia857f0">Novel</name>
    </item>
    <item handle="bbbbbbbbbb222" parent="aaaaaaaaaa111" root="aaaaaaaaaa111" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H2" wordCount="15" />
      <name active="yes">Chapter One</name>
    </item>
    <item handle="cccccccccc333" parent="None" root="cccccccccc333" order="1" type="ROOT" class="CHARACTER">
      <meta expanded="yes" />
      <name>Characters</name>
    </item>
    <item handle="dddddddddd444" parent="cccccccccc333" root="cccccccccc333" order="0" type="FILE" class="CHARACTER" layout="NOTE">
      <meta heading="H1" wordCount="8" />
      <name>Jane Smith</name>
    </item>
    <item handle="eeeeeeeeee555" parent="cccccccccc333" root="cccccccccc333" order="1" type="FILE" class="CHARACTER" layout="NOTE">
      <meta heading="H1" wordCount="10" />
      <name>John and Bob</name>
    </item>
    <item handle="ffffffffff666" parent="None" root="ffffffffff666" order="2" type="ROOT" class="WORLD">
      <meta expanded="yes" />
      <name>World</name>
    </item>
    <item handle="6666666666666" parent="ffffffffff666" root="ffffffffff666" order="0" type="FILE" class="WORLD" layout="NOTE">
      <meta heading="H1" wordCount="4" />
      <name>Earth</name>
    </item>
    <item handle="7777777777777" parent="None" root="7777777777777" order="3" type="ROOT" class="PLOT">
      <meta expanded="yes" />
      <name>Plot</name>
    </item>
    <item handle="8888888888888" parent="7777777777777" root="7777777777777" order="0" type="FILE" class="PLOT" layout="NOTE">
      <meta heading="H1" wordCount="6" />
      <name>Main Plot</name>
    </item>
    <item handle="9999999999999" parent="None" root="9999999999999" order="4" type="ROOT" class="ARCHIVE">
      <meta expanded="no" />
      <name>Archive</name>
    </item>
    <item handle="aaaaaaaaaaaaa" parent="9999999999999" root="9999999999999" order="0" type="FILE" class="ARCHIVE" layout="NOTE">
      <meta heading="H1" wordCount="3" />
      <name>Old Note</name>
    </item>
    <item handle="bbbbbbbbbbbbb" parent="None" root="bbbbbbbbbbbbb" order="5" type="ROOT" class="TRASH">
      <meta expanded="no" />
      <name>Trash</name>
    </item>
    <item handle="ccccccccccccc" parent="bbbbbbbbbbbbb" root="bbbbbbbbbbbbb" order="0" type="FILE" class="TRASH" layout="NOTE">
      <meta heading="H1" wordCount="3" />
      <name>Deleted Note</name>
    </item>
  </content>
</novelWriterXML>
"""

CHAPTER_MD = """\
## Chapter One

@pov: Jane
@location: Earth
@plot: Main
@story: Scene1

%Synopsis: Chapter synopsis.

Chapter text.

### Scene One

@tag: Scene1
@pov: John
@char: John
@mention: Jane

Scene One text.

### Scene Two

@char: John, jane
@location: Earth

Scene Two text.
"""

JANE_MD = """\
# Jane Smith

@tag: Jane | Jane Smith

@char: John
@mention: Bob, Atlantis

Jane's bio.
"""

JOHN_BOB_MD = """\
# John Smith

@tag: John | John Smith

@char: Bob

John's bio.

# Bob Smith

@tag: Bob | Robert Smith

@char: john

Bob's bio.
"""

EARTH_MD = """\
# Earth

@tag: Earth

The homeworld.
"""

PLOT_MD = """\
# Main

@tag: Main | Main Plot

The main arc.

# Main Again

@tag: main

Duplicate section.
"""

ARCHIVE_MD = """\
# Old Note

@tag: Archived

Archived.
"""

TRASH_MD = """\
# Deleted Note

@tag: Trashed

Deleted.
"""

TAG_DOCS = {
    "bbbbbbbbbb222": CHAPTER_MD,
    "dddddddddd444": JANE_MD,
    "eeeeeeeeee555": JOHN_BOB_MD,
    "6666666666666": EARTH_MD,
    "8888888888888": PLOT_MD,
    "aaaaaaaaaaaaa": ARCHIVE_MD,
    "ccccccccccccc": TRASH_MD,
}


@pytest.fixture()
def tags_project_path(make_project) -> Path:
    """Path of the synthetic Phase 2 tag project."""
    return make_project(TAGS_XML, docs=TAG_DOCS)


@pytest.fixture()
def tags_project(tags_project_path) -> Project:
    """The synthetic tag project above, opened."""
    return Project(tags_project_path)


# --- Phase 3 analysis project ----------------------------------------------------
# Exercises: continuity gaps (undefined @pov/@char/@mention references, an
# unused tag, scenes without POV, missing synopses), a timeline across
# chapter, scene and partition levels with @plot/@location data, POV
# grouping including an undefined POV value, targetSkipRoots, per-status
# word counts, and a @plot reference chain for the prompts. Word counts are
# chosen so the report assertions below are exact (prose-only split).

ANALYSIS_XML = """\
<?xml version='1.0' encoding='utf-8'?>
<novelWriterXML appVersion="26.2.3" hexVersion="0x260203f0" fileVersion="1.6" fileRevision="0" timeStamp="2026-01-01 00:00:00">
  <project id="11111111-1111-1111-1111-111111111111" saveCount="3" autoCount="1" editTime="60" indexRevision="5">
    <name>Analysis Project</name>
    <author>Tester</author>
  </project>
  <settings>
    <doBackup>yes</doBackup>
    <status>
      <entry key="sf12341" count="1" color="#969896" shape="STAR">New</entry>
      <entry key="s78ea90" count="0" color="green" shape="STAR">Finished</entry>
    </status>
    <importance>
      <entry key="ia857f0" count="2" color="faded" shape="STAR">None</entry>
    </importance>
    <autoReplace></autoReplace>
    <projectTarget date="None" last="0" mode="words">5000</projectTarget>
    <dailyTarget auto="no" last="0" date="2026-01-01">1000</dailyTarget>
    <targetSkipRoots>
      <entry>cccccccccc333</entry>
    </targetSkipRoots>
  </settings>
  <content items="11" novelWords="19" notesWords="9" novelChars="110" notesChars="50">
    <item handle="aaaaaaaaaa111" parent="None" root="aaaaaaaaaa111" order="0" type="ROOT" class="NOVEL">
      <meta expanded="yes" />
      <name status="sf12341" import="ia857f0">Novel</name>
    </item>
    <item handle="bbbbbbbbbb222" parent="aaaaaaaaaa111" root="aaaaaaaaaa111" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H2" wordCount="15" />
      <name status="sf12341" import="ia857f0">Chapter One</name>
    </item>
    <item handle="cccccccccc333" parent="None" root="cccccccccc333" order="1" type="ROOT" class="NOVEL">
      <meta expanded="yes" />
      <name status="sf12341" import="ia857f0">Skip Root</name>
    </item>
    <item handle="dddddddddd444" parent="cccccccccc333" root="cccccccccc333" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta heading="H1" wordCount="4" />
      <name status="s78ea90" import="ia857f0">Other Scene</name>
    </item>
    <item handle="eeeeeeeeee555" parent="None" root="eeeeeeeeee555" order="2" type="ROOT" class="CHARACTER">
      <meta expanded="yes" />
      <name>Characters</name>
    </item>
    <item handle="ffffffffff666" parent="eeeeeeeeee555" root="eeeeeeeeee555" order="0" type="FILE" class="CHARACTER" layout="NOTE">
      <meta heading="H1" wordCount="2" />
      <name>Jane Smith</name>
    </item>
    <item handle="6666666666666" parent="eeeeeeeeee555" root="eeeeeeeeee555" order="1" type="FILE" class="CHARACTER" layout="NOTE">
      <meta heading="H1" wordCount="2" />
      <name>Ghost</name>
    </item>
    <item handle="5555555555555" parent="None" root="5555555555555" order="3" type="ROOT" class="PLOT">
      <meta expanded="yes" />
      <name>Plot</name>
    </item>
    <item handle="4444444444444" parent="5555555555555" root="5555555555555" order="0" type="FILE" class="PLOT" layout="NOTE">
      <meta heading="H1" wordCount="3" />
      <name>Quest</name>
    </item>
    <item handle="9999999999999" parent="None" root="9999999999999" order="4" type="ROOT" class="WORLD">
      <meta expanded="yes" />
      <name>Locations</name>
    </item>
    <item handle="7777777777777" parent="9999999999999" root="9999999999999" order="0" type="FILE" class="WORLD" layout="NOTE">
      <meta heading="H1" wordCount="2" />
      <name>Earth</name>
    </item>
  </content>
</novelWriterXML>
"""

ANALYSIS_CHAPTER_MD = """\
## Chapter One

@pov: Jane, Stranger
@location: Earth
@plot: Quest

%Synopsis: Chapter synopsis.

Chapter body text with five words exactly.

### Scene One

@focus: Jane
@char: John

Scene one body.

### Scene Two

Scene two body text here.
"""

ANALYSIS_OTHER_MD = """\
# Other

@pov: Jane

Other chapter prose here.
"""

ANALYSIS_JANE_MD = """\
# Jane Smith

@tag: Jane | Jane Smith

@mention: Atlantis

Jane's note.
"""

ANALYSIS_GHOST_MD = """\
# Ghost

@tag: Ghost

Ghost note.
"""

ANALYSIS_QUEST_MD = """\
# Quest

@tag: Quest

Find the sword.
"""

ANALYSIS_EARTH_MD = """\
# Earth

@tag: Earth

The homeworld.
"""

ANALYSIS_DOCS = {
    "bbbbbbbbbb222": ANALYSIS_CHAPTER_MD,
    "dddddddddd444": ANALYSIS_OTHER_MD,
    "ffffffffff666": ANALYSIS_JANE_MD,
    "6666666666666": ANALYSIS_GHOST_MD,
    "4444444444444": ANALYSIS_QUEST_MD,
    "7777777777777": ANALYSIS_EARTH_MD,
}


@pytest.fixture()
def analysis_project_path(make_project) -> Path:
    """Path of the synthetic Phase 3 analysis project."""
    return make_project(ANALYSIS_XML, docs=ANALYSIS_DOCS)


@pytest.fixture()
def analysis_project(analysis_project_path) -> Project:
    """The synthetic Phase 3 analysis project, opened."""
    return Project(analysis_project_path)
