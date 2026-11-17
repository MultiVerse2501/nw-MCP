"""Shared pytest fixtures and synthetic project helpers."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.constants import CONTENT_DIR_NAME, LOCK_FILE_NAME, PROJECT_FILE_NAME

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
