"""Integration tests against the real example project on this machine.

Skipped when ``C:\\Users\\takan\\nw\\Sample Project`` (format 1.6, written
by novelWriter 26.2.3) is not present. Expected values come from the
survey recorded in staged-plan/source-of-truth-map.md.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.domain.outline import build_outline
from nw_mcp.mcp_layer import read_tools
from nw_mcp.storage.project import Project

SAMPLE_PROJECT_PATH = Path(r"C:\Users\takan\nw\Sample Project")

pytestmark = pytest.mark.skipif(
    not SAMPLE_PROJECT_PATH.exists(), reason="sample project not present on this machine"
)


@pytest.fixture(scope="module")
def project() -> Project:
    return Project(SAMPLE_PROJECT_PATH)


def test_project_loads(project: Project) -> None:
    parsed = project.load()

    assert parsed.meta.file_version == "1.6"
    assert parsed.meta.app_version == "26.2.3"
    assert parsed.meta.name == "Sample Project"
    assert parsed.meta.author == "Jane Smith"
    assert len(parsed.items) == 38
    assert parsed.novel_words == 5561
    assert parsed.notes_words == 601
    assert parsed.novel_chars == 29419
    assert parsed.notes_chars == 3295
    assert parsed.project_target == 15000
    assert parsed.project_target_mode == "words"
    assert parsed.daily_target == 1000
    assert parsed.target_skip_roots == ("d2d81f4831814",)
    assert [label.label for label in parsed.status_labels][:3] == ["New", "Notes", "Started"]

    novel_roots = [r for r in parsed.items if r.item_type == "ROOT" and r.item_class == "NOVEL"]
    assert [r.name for r in novel_roots] == ["Novel", "Alice in Wonderland (Sample)"]


def test_outline_on_sample(project: Project) -> None:
    entries = build_outline(project)
    titles = [entry.title for entry in entries]

    assert "Making a Scene" in titles
    assert "Down the Rabbit-Hole" in titles
    assert "Old File" not in titles  # archive, off by default
    assert "Delete Me!" not in titles  # trash, never
    assert "A Note on Structure" not in titles  # layout NOTE

    scene = next(entry for entry in entries if entry.title == "Making a Scene")
    assert scene.level == 3
    assert scene.keywords["pov"] == ("Jane",)
    assert scene.keywords["char"] == ("John", "Jane")
    assert scene.keywords["location"] == ("Earth",)
    assert scene.keywords["mention"] == ("Space",)

    # A scene document nested under a chapter document (tree parent).
    where = next(entry for entry in entries if entry.title == "Where is John?")
    assert where.level == 3


def test_tools_on_sample(project: Project) -> None:
    config = Config(project_path=SAMPLE_PROJECT_PATH)

    info = read_tools.get_project_info(config)
    assert info["project"]["title"] == "Sample Project"
    assert info["project"]["items"]["total"] == 38
    assert info["project"]["word_counts"]["novel_words"] == 5561

    tree = read_tools.list_tree(config, item_class="WORLD")
    labels = {entry["label"] for entry in tree["tree"]}
    assert {"Earth", "Space", "Mars"} <= labels

    doc = read_tools.read_document(config, title="Making a Scene")
    assert doc["label"] == "Making a Scene"
    assert "@pov: Jane" in doc["text"]

    section = read_tools.read_section(config, doc["handle"], heading="Some Section")
    assert section["heading"]["title"] == "Some Section Here"
    assert section["heading"]["level"] == 4

    search = read_tools.search_text(config, query="Rabbit")
    assert search["total_matches"] >= 1
    assert any("Rabbit" in match["snippet"] for match in search["matches"])
