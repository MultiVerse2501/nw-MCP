"""Integration tests against the real example project on this machine.

Skipped when ``C:\\Users\\takan\\nw\\Sample Project`` (format 1.6, written
by novelWriter 26.2.3) is not present. Expected values come from the
survey recorded in staged-plan/source-of-truth-map.md, re-surveyed
2026-11-22 (staged-plan/tmp/resurvey_sample.py) after the Phase 5
native-verification writes of 2026-11-21 landed in the sample: created
scene "After the Search" (b60c7940d2734, +7 words), plus a 10-word
paragraph, a one-line prose replacement and an added ``@char: Bob`` — all
in "Where is John?" (b4fef342a2591). novelWriter re-saved the project
afterwards, refreshing the recorded counters (5561 -> 5581 novel words).
These pins follow that state; the Phase 6 committed fixtures will
decouple the suite from this mutable real project.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nw_mcp.config import Config
from nw_mcp.domain import analysis
from nw_mcp.domain.outline import build_outline
from nw_mcp.domain.tags import build_tag_index, find_scenes, get_tag
from nw_mcp.mcp_layer import analysis_tools, prompts, read_tools, resources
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
    assert len(parsed.items) == 39
    assert parsed.novel_words == 5581
    assert parsed.notes_words == 601
    assert parsed.novel_chars == 29545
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
    assert info["project"]["items"]["total"] == 39
    assert info["project"]["word_counts"]["novel_words"] == 5581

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


# --- Phase 3: analysis ---------------------------------------------------------------


def test_continuity_report_on_sample(project: Project) -> None:
    report = analysis.continuity_report(project)

    assert report["undefined_references"] == {}  # every sample reference resolves
    assert {tag["tag"] for tag in report["unused_tags"]} == {"formatting", "scene"}
    assert report["duplicate_count"] == 0

    assert [(entry["title"], entry["word_count"]) for entry in report["headings_without_pov"]] == [
        ("My Novel", 57),
        ("Part One", 16),
        ("Basic Formatting", 76),
        ("Some Section Here", 77),
        ("Text Alignment and Indentation", 109),
        ("Interlude", 103),
        ("After the Search", 7),  # created by the Phase 5 live verification
        ("Alice\u2019s Adventures in Wonderland", 95),
    ]
    assert report["missing_synopses_count"] == 16  # So it Begins is the only section with one


def test_character_timeline_on_sample(project: Project) -> None:
    timeline = analysis.character_timeline(project, "Jane")

    assert timeline["display_name"] == "Jane Smith"
    assert timeline["summary"] == {
        "appearances": 5,
        "roles": {"char": 1, "focus": 1, "pov": 4},
        "locations": ["Earth", "Space"],
    }
    first = timeline["appearances"][0]
    assert (first["title"], first["roles"]) == ("Making a Scene", ["pov", "char"])
    assert (first["locations"], first["word_count"]) == (["Earth"], 339)
    last = timeline["appearances"][-1]
    assert (last["title"], last["locations"]) == ("Where is John?", ["Space"])


def test_pov_distribution_on_sample(project: Project) -> None:
    dist = analysis.pov_distribution(project)

    assert [pov["tag"] for pov in dist["povs"]] == ["jane", "john", "alice"]  # story order
    jane, john, alice = dist["povs"]
    assert (jane["entries"], jane["word_count"]) == (4, 413)  # +10 from the live append
    assert jane["chapters"] == ["Basic Formatting", "So it Begins"]
    assert (john["entries"], john["word_count"]) == (2, 113)
    assert (alice["entries"], alice["word_count"]) == (3, 4246)
    assert alice["chapters"] == ["Down the Rabbit-Hole", "The Pool of Tears"]
    assert len(dist["headings_without_pov"]) == 8


def test_word_count_report_on_sample(project: Project) -> None:
    report = analysis.word_count_report(project)

    assert report["computed"]["novel_words"] == 5497
    assert report["computed"]["notes_words"] == 562
    assert report["recorded"]["novel_words"] == 5581
    assert report["recorded"]["notes_words"] == 601

    assert report["target"]["novel_words_toward_target"] == 1156  # minus skipped Alice root
    assert report["target"]["project_target"] == 15000
    assert report["target"]["percent"] == 7.7
    assert report["skip_roots"] == [
        {"handle": "d2d81f4831814", "label": "Alice in Wonderland (Sample)"}
    ]

    roots = {root["label"]: root for root in report["by_root"]}
    assert roots["Novel"]["novel_words"] == 1156
    assert roots["Alice in Wonderland (Sample)"]["skipped"] is True

    outline = {row["title"]: row for row in report["outline"]}
    assert outline["So it Begins"]["own_words"] == 15
    assert (
        outline["So it Begins"]["total_words"] == 90
    )  # + Where is John? + We Found John! + After the Search
    assert outline["Basic Formatting"]["total_words"] == 705
    assert outline["Part One"]["total_words"] == 914
    assert outline["Down the Rabbit-Hole"]["total_words"] == 2141
    assert outline["The Pool of Tears"]["total_words"] == 2105
    assert report["outline_word_sum"] == 5312
    assert report["unsectioned_novel_words"] == 185  # Introduction + pre-heading text


def test_phase3_tools_on_sample(project: Project) -> None:
    config = Config(project_path=SAMPLE_PROJECT_PATH)

    timeline = analysis_tools.character_timeline(config, "jane")
    assert timeline["appearance_count"] == 5 and timeline["truncated"] is False
    assert "error" in analysis_tools.character_timeline(config, "Nobody")

    dist = analysis_tools.pov_distribution(config)
    assert dist["summary"]["pov_characters"] == 3

    audit = analysis_tools.continuity_report(config)
    assert audit["unused_count"] == 2 and audit["truncated"] is False

    counts = analysis_tools.word_count_report(config)
    assert counts["computed"]["novel_words"] == 5497
    assert counts["target"]["percent"] == 7.7


def test_phase3_prompts_on_sample(project: Project) -> None:
    config = Config(project_path=SAMPLE_PROJECT_PATH)

    text = prompts.check_continuity(config, "jane")
    assert "Jane Smith" in text and "Making a Scene" in text
    assert "story order" in text

    text = prompts.summarize_chapter(config, "So it Begins")
    assert "Where is John?" in text and "We Found John!" in text

    # Any outline level is summarizable; siblings are not children.
    text = prompts.summarize_chapter(config, "Making a Scene")
    assert "level 3" in text
    assert "Some Section Here" in text and "Text Alignment and Indentation" in text
    assert "Another Scene" not in text  # sibling scene, not a child

    # Two roots share the document label "Title Page" -> ambiguous, not silent.
    text = prompts.summarize_chapter(config, "Title Page")
    assert "matches several headings" in text
    assert "My Novel" in text and "Adventures" in text

    text = prompts.review_pacing(config)
    assert "povs" in text and "headings_without_pov" in text

    # The sample defines no PLOT tags at all.
    text = prompts.find_plot_threads(config, "Nothing")
    assert "PLOT" in text


def _line_change(old: bytes, new: bytes) -> tuple[list[str], list[str]]:
    """Removed and added lines between the two file versions (with endings)."""
    import difflib

    old_lines = old.decode("utf-8").splitlines(keepends=True)
    new_lines = new.decode("utf-8").splitlines(keepends=True)
    diff = list(difflib.ndiff(old_lines, new_lines))
    removed = [line[2:] for line in diff if line.startswith("- ")]
    added = [line[2:] for line in diff if line.startswith("+ ")]
    return removed, added


def test_phase4_write_round_trip_on_copy(tmp_path: Path) -> None:
    """Run both Phase 4 write tools on a copy of the real sample project.

    Proxy for the plan's Phase 4 round-trip acceptance: the byte diff must
    be exactly the intended line, and the read layers must see the change.
    (Opening the copy in novelWriter itself stays a manual step.)
    """
    import shutil

    from nw_mcp.mcp_layer import write_tools

    copy = tmp_path / "sample-copy"
    shutil.copytree(SAMPLE_PROJECT_PATH, copy)
    lock = copy / "nwProject.lock"
    if lock.exists():
        lock.unlink()  # the copy is ours; the real project stays untouched

    config = Config(project_path=copy, allow_write=True)

    # 1. Replace the one %Synopsis line of the single-section doc.
    target = copy / "content" / "88706ddc78b1b.md"  # "So it Begins"
    old = target.read_bytes()
    result = write_tools.update_synopsis(config, "88706ddc78b1b", "Set by the MCP server.")
    assert "error" not in result
    removed, added = _line_change(old, target.read_bytes())
    assert removed and added and len(removed) == len(added) == 1
    assert removed[0].startswith("%Synopsis:") and "MCP server." in added[0]
    assert Path(result["backup"]).read_bytes() == old

    # 2. The scene has no @char line yet -> add creates it after @pov.
    # ("Where is John?" was the original target but carries "@char: Bob"
    # since the Phase 5 live verification, so the target moved to its
    # sibling scene "We Found John!".)
    target = copy / "content" / "ae7339df26ded.md"  # "We Found John!"
    old = target.read_bytes()
    result = write_tools.update_metadata(config, "ae7339df26ded", "char", ["Bob"], mode="add")
    assert "error" not in result
    removed, added = _line_change(old, target.read_bytes())
    assert removed == [] and added == ["@char: Bob\n"]

    # 3. The read layers agree with the writes.
    project = Project(copy)
    outline = {entry.title: entry for entry in build_outline(project)}
    assert outline["So it Begins"].synopsis == "Set by the MCP server."
    scenes = find_scenes(project, {"char": "Bob"})
    assert any(entry.title == "We Found John!" for entry in scenes)
