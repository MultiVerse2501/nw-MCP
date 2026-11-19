"""Unit tests for the tag index, lookup and scene filters (Phase 2).

The synthetic project they run against lives in conftest.py (``TAGS_XML``,
``TAG_DOCS``, ``tags_project`` fixture): a project with novel, character,
world, plot, archive and trash roots, tags defined on notes and on a novel
scene, display names, mutual note references, a forward ``@story``
reference, case variants, an undefined reference, and a duplicate tag.
"""

from __future__ import annotations

import pytest

from nw_mcp.domain.tags import build_tag_index, find_scenes, get_tag
from nw_mcp.errors import TagNotFoundError
from nw_mcp.storage.project import Project

# --- build_tag_index -------------------------------------------------------------


def test_definitions_and_categories(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    assert set(index.definitions) == {"jane", "john", "bob", "earth", "main", "scene1"}
    by_tag = {tag: defs[0] for tag, defs in index.definitions.items()}
    assert by_tag["jane"].category == "CHARACTER"
    assert by_tag["earth"].category == "WORLD"
    assert by_tag["main"].category == "PLOT"
    assert by_tag["scene1"].category == "NOVEL"  # tags on novel documents are legal
    assert by_tag["jane"].handle == "dddddddddd444"
    assert by_tag["jane"].label == "Jane Smith"
    assert by_tag["jane"].root_label == "Characters"


def test_display_name_split(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    jane = index.definitions["jane"][0]
    assert jane.name == "Jane"
    assert jane.display_name == "Jane Smith"
    earth = index.definitions["earth"][0]
    assert earth.display_name == "Earth"  # no '|': display falls back to the name


def test_tag_heading_positions(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    scene1 = index.definitions["scene1"][0]
    assert scene1.heading_index == 1  # second section of the chapter document
    assert scene1.heading is not None
    assert scene1.heading.title == "Scene One"
    assert scene1.heading.level == 3


def test_references_grouped_per_heading(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    jane_refs = [
        (ref.handle, ref.heading_index, ref.keywords)
        for ref in index.references
        if ref.tag == "jane"
    ]
    assert ("bbbbbbbbbb222", 0, ("pov",)) in jane_refs  # chapter section
    assert ("bbbbbbbbbb222", 2, ("char",)) in jane_refs  # Scene Two
    assert ("bbbbbbbbbb222", 1, ("mention",)) in jane_refs  # Scene One mention

    # One tag, several keywords on one heading -> one entry per keyword group.
    chapter_only = [
        ref for ref in index.references if ref.handle == "bbbbbbbbbb222" and ref.heading_index == 0
    ]
    assert {ref.tag: ref.keywords for ref in chapter_only} == {
        "jane": ("pov",),
        "earth": ("location",),
        "main": ("plot",),
        "scene1": ("story",),
    }


def test_references_case_insensitive(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    # Bob's note references 'john' lowercase; John's tag is authored 'John'.
    lower = [
        ref for ref in index.references if ref.handle == "eeeeeeeeee555" and ref.heading_index == 1
    ]
    assert len(lower) == 1
    assert lower[0].tag == "john"
    assert lower[0].keywords == ("char",)


def test_story_reference_forward_defined(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    story_refs = [ref for ref in index.references if "story" in ref.keywords]
    assert len(story_refs) == 1
    assert story_refs[0].tag == "scene1"
    assert story_refs[0].handle == "bbbbbbbbbb222"


def test_undefined_reference_recorded(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    assert len(index.undefined) == 1
    gap = index.undefined[0]
    assert gap.tag == "Atlantis"
    assert gap.keyword == "mention"
    assert gap.handle == "dddddddddd444"


def test_duplicate_tag_recorded(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    assert len(index.definitions["main"]) == 2  # 'Main' and case-variant 'main'
    assert [d.heading_index for d in index.definitions["main"]] == [0, 1]


def test_trash_never_indexed(tags_project: Project) -> None:
    index = build_tag_index(tags_project)

    assert "trashed" not in index.definitions


def test_archive_follows_flag(tags_project: Project) -> None:
    default = build_tag_index(tags_project)
    assert "archived" not in default.definitions

    included = build_tag_index(tags_project, include_archive=True)
    assert "archived" in included.definitions
    assert included.definitions["archived"][0].category == "ARCHIVE"


# --- get_tag ---------------------------------------------------------------------


def test_get_tag_definition_and_references(tags_project: Project) -> None:
    lookup = get_tag(tags_project, "Jane")

    assert not lookup.ambiguous
    assert lookup.definition is not None
    assert lookup.definition.display_name == "Jane Smith"
    assert lookup.definition.category == "CHARACTER"
    assert {ref.handle for ref in lookup.references} == {"bbbbbbbbbb222"}
    # Default drops the mention-only reference (Scene One talks about Jane).
    assert len(lookup.references) == 2  # chapter pov, Scene Two char

    including = get_tag(tags_project, "Jane", include_mentions=True)
    assert len(including.references) == 3  # + Scene One mention


def test_get_tag_is_case_insensitive(tags_project: Project) -> None:
    lookup = get_tag(tags_project, "JANE")

    assert lookup.definition is not None
    assert lookup.definition.tag == "jane"


def test_get_tag_mention_filter(tags_project: Project) -> None:
    # Bob is referenced only via @mention (Jane's note) and @char (his own note).
    without = get_tag(tags_project, "bob", include_mentions=False)
    assert [(ref.handle, ref.keywords) for ref in without.references] == [
        ("eeeeeeeeee555", ("char",))
    ]

    with_mentions = get_tag(tags_project, "bob", include_mentions=True)
    assert len(with_mentions.references) == 2


def test_get_tag_not_found(tags_project: Project) -> None:
    with pytest.raises(TagNotFoundError) as excinfo:
        get_tag(tags_project, "Nobody")
    assert "Nobody" in str(excinfo.value)
    assert "list_tags" in str(excinfo.value)


def test_get_tag_duplicate_is_ambiguous(tags_project: Project) -> None:
    lookup = get_tag(tags_project, "Main")

    assert lookup.ambiguous
    assert lookup.definition is None
    assert lookup.references == ()
    assert len(lookup.candidates) == 2
    assert {candidate.heading_index for candidate in lookup.candidates} == {0, 1}


def test_get_tag_archive_tag_hidden_by_default(tags_project: Project) -> None:
    with pytest.raises(TagNotFoundError):
        get_tag(tags_project, "Archived")

    lookup = get_tag(tags_project, "Archived", include_archive=True)
    assert not lookup.ambiguous
    assert lookup.definition is not None
    assert lookup.definition.category == "ARCHIVE"


# --- find_scenes -------------------------------------------------------------------


def _titles(project: Project, **filters: str) -> list[str]:
    return [entry.title for entry in find_scenes(project, filters)]


def test_find_scenes_no_inheritance(tags_project: Project) -> None:
    # The chapter declares @pov: Jane; its scenes do not. Only the chapter
    # matches -- a scene without its own @pov must not inherit it.
    assert _titles(tags_project, pov="Jane") == ["Chapter One"]


def test_find_scenes_and_filters(tags_project: Project) -> None:
    assert _titles(tags_project, pov="Jane", location="Earth") == ["Chapter One"]
    assert _titles(tags_project, pov="John", location="Earth") == []  # nobody has both


def test_find_scenes_multiple_values(tags_project: Project) -> None:
    # Scene Two's @char lists both John and jane.
    assert _titles(tags_project, char="John") == ["Scene One", "Scene Two"]


def test_find_scenes_case_insensitive(tags_project: Project) -> None:
    assert _titles(tags_project, pov="JANE") == ["Chapter One"]
    assert _titles(tags_project, char="JOHN") == ["Scene One", "Scene Two"]


def test_find_scenes_mention_and_story(tags_project: Project) -> None:
    assert _titles(tags_project, mention="Jane") == ["Scene One"]
    assert _titles(tags_project, story="Scene1") == ["Chapter One"]


def test_find_scenes_unknown_or_blank_filters(tags_project: Project) -> None:
    assert _titles(tags_project, pov="Atlantis") == []
    assert _titles(tags_project, pov="  ") == ["Chapter One", "Scene One", "Scene Two"]
    assert _titles(tags_project) == ["Chapter One", "Scene One", "Scene Two"]
