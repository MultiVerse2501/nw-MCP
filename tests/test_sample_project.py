"""Integration tests against the real example project on this machine.

Skipped when ``C:\\Users\\takan\\nw\\Sample Project`` (format 1.6, written
by novelWriter 26.2.3) is not present. Expected values come from the
survey recorded in staged-plan/source-of-truth-map.md.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.domain.outline import build_outline
from nw_mcp.domain.tags import build_tag_index, find_scenes, get_tag
from nw_mcp.mcp_layer import read_tools, resources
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


# --- Phase 2: story bible ---------------------------------------------------------


def test_tag_index_on_sample(project: Project) -> None:
    index = build_tag_index(project)

    assert set(index.definitions) == {
        "jane",
        "john",
        "bob",
        "alice",
        "earth",
        "space",
        "mars",
        "by the river",
        "down the rabbit-hole",
        "formatting",  # tag on a novel document (legal since novelWriter 2.6)
        "scene",
    }
    jane = index.definitions["jane"][0]
    assert jane.display_name == "Jane Smith"
    assert jane.category == "CHARACTER"
    assert jane.handle == "bb2c23b3c42cc"
    assert index.definitions["scene"][0].category == "NOVEL"
    assert index.undefined == ()  # every reference in the sample resolves


def test_jane_references_on_sample(project: Project) -> None:
    index = build_tag_index(project)

    jane_refs = {
        (ref.handle, ref.heading_index, ref.keywords)
        for ref in index.references
        if ref.tag == "jane"
    }
    assert ("88706ddc78b1b", 0, ("pov",)) in jane_refs  # So it Begins (chapter)
    assert ("636b6aa9b697b", 0, ("pov", "char")) in jane_refs  # Making a Scene
    assert ("b4fef342a2591", 0, ("pov",)) in jane_refs  # Where is John?
    assert ("bc0cbd2a407f3", 0, ("focus",)) in jane_refs  # Another Scene
    assert ("bc0cbd2a407f3", 1, ("pov",)) in jane_refs  # More Scenes
    assert len(jane_refs) == 5  # Jane's own note carries no references


def test_get_tag_on_sample(project: Project) -> None:
    lookup = get_tag(project, "Jane")
    assert not lookup.ambiguous
    assert lookup.definition is not None
    assert lookup.definition.display_name == "Jane Smith"
    assert len(lookup.references) == 5

    space = get_tag(project, "Space")
    assert len(space.references) == 3  # @location: Where is John?, Earth note, Mars note
    space_all = get_tag(project, "Space", include_mentions=True)
    assert len(space_all.references) == 4  # + @mention in Making a Scene


def test_find_scenes_on_sample(project: Project) -> None:
    pov_jane = [entry.title for entry in find_scenes(project, {"pov": "Jane"})]
    assert pov_jane == ["Making a Scene", "More Scenes", "So it Begins", "Where is John?"]

    pov_john = [entry.title for entry in find_scenes(project, {"pov": "John"})]
    assert pov_john == ["Another Scene", "We Found John!"]

    both = [entry.title for entry in find_scenes(project, {"pov": "Jane", "location": "Space"})]
    assert both == ["Where is John?"]

    mars = [entry.title for entry in find_scenes(project, {"location": "Mars"})]
    assert mars == ["We Found John!"]

    rabbit = [entry.title for entry in find_scenes(project, {"location": "Down the Rabbit-Hole"})]
    assert rabbit == [
        "Alice getting very tired",
        "What a curious feeling!",
        "Curiouser and curiouser!",
    ]


def test_phase2_tools_on_sample(project: Project) -> None:
    config = Config(project_path=SAMPLE_PROJECT_PATH)

    tags = read_tools.list_tags(config)
    assert set(tags["tags"]) == {"CHARACTER", "WORLD", "NOVEL"}
    assert tags["tag_count"] == 11
    assert {e["tag"] for e in tags["tags"]["CHARACTER"]} == {"jane", "john", "bob", "alice"}

    got = read_tools.get_tag(config, "jane")
    assert got["definition"]["handle"] == "bb2c23b3c42cc"
    assert got["reference_count"] == 5
    assert got["display_name"] == "Jane Smith"

    scenes = read_tools.find_scenes(config, pov="Jane")
    assert scenes["match_count"] == 4
    assert scenes["filters"] == {"pov": "Jane"}

    doc_resource = json.loads(resources.document_resource(config, "b4fef342a2591"))
    assert doc_resource["label"] == "Where is John?"
    assert "@pov: Jane" in doc_resource["text"]
