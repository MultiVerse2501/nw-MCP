"""Tests for the Phase 2 MCP tool wrappers: list_tags, get_tag, find_scenes."""

from __future__ import annotations

from nw_mcp.config import Config
from nw_mcp.mcp_layer import read_tools


def _config(project) -> Config:
    return Config(project_path=project.path)


# --- list_tags ------------------------------------------------------------------


def test_list_tags_grouped_by_category(tags_project) -> None:
    result = read_tools.list_tags(_config(tags_project))
    assert "error" not in result

    assert set(result["tags"]) == {"CHARACTER", "WORLD", "PLOT", "NOVEL"}
    tags = {entry["tag"] for entries in result["tags"].values() for entry in entries}
    assert tags == {"jane", "john", "bob", "earth", "main", "scene1"}
    assert result["tag_count"] == 6


def test_list_tags_entry_shape(tags_project) -> None:
    result = read_tools.list_tags(_config(tags_project))
    jane = next(e for entries in result["tags"].values() for e in entries if e["tag"] == "jane")
    assert jane["name"] == "Jane"
    assert jane["display_name"] == "Jane Smith"
    assert jane["category"] == "CHARACTER"
    assert jane["handle"] == "dddddddddd444"
    assert jane["label"] == "Jane Smith"
    assert jane["heading"]["title"] == "Jane Smith"
    assert "ambiguous" not in jane


def test_list_tags_class_filter(tags_project) -> None:
    result = read_tools.list_tags(_config(tags_project), item_class="character")
    assert set(result["tags"]) == {"CHARACTER"}
    assert result["tag_count"] == 3


def test_list_tags_unknown_class_empty(tags_project) -> None:
    result = read_tools.list_tags(_config(tags_project), item_class="TIMELINE")
    assert result["tags"] == {}
    assert result["tag_count"] == 0


def test_list_tags_flags_ambiguous(tags_project) -> None:
    result = read_tools.list_tags(_config(tags_project))
    main = next(e for entries in result["tags"].values() for e in entries if e["tag"] == "main")
    assert main.get("ambiguous") is True


def test_list_tags_without_project(config) -> None:
    result = read_tools.list_tags(config)
    assert "error" in result


def test_list_tags_truncation(tags_project) -> None:
    config = Config(project_path=tags_project.path, max_chars=200)
    result = read_tools.list_tags(config)
    assert result["truncated"] is True
    assert result["tag_count"] == 6  # count reflects the untruncated index
    assert len([e for entries in result["tags"].values() for e in entries]) < 6


# --- get_tag --------------------------------------------------------------------


def test_get_tag_full_shape(tags_project) -> None:
    result = read_tools.get_tag(_config(tags_project), "Jane")
    assert "error" not in result

    assert result["tag"] == "jane"
    assert result["display_name"] == "Jane Smith"
    assert result["definition"]["handle"] == "dddddddddd444"
    assert result["document"]["label"] == "Jane Smith"
    assert "@tag: Jane | Jane Smith" in result["document"]["text"]
    assert result["document"]["next_offset"] is None
    assert result["reference_count"] == 2
    assert result["include_mentions"] is False
    assert result["truncated"] is False
    assert {tuple(ref["keywords"]) for ref in result["references"]} == {("pov",), ("char",)}
    assert all(ref["heading"] is not None for ref in result["references"])


def test_get_tag_mentions_flag(tags_project) -> None:
    result = read_tools.get_tag(_config(tags_project), "Jane", include_mentions=True)
    assert result["include_mentions"] is True
    assert result["reference_count"] == 3


def test_get_tag_not_found(tags_project) -> None:
    result = read_tools.get_tag(_config(tags_project), "Nobody")
    assert "error" in result
    assert "list_tags" in result["error"]


def test_get_tag_blank_rejected(tags_project) -> None:
    assert "error" in read_tools.get_tag(_config(tags_project), "   ")


def test_get_tag_ambiguous(tags_project) -> None:
    result = read_tools.get_tag(_config(tags_project), "Main")
    assert result["ambiguous"] is True
    assert len(result["candidates"]) == 2
    assert {c["heading"]["title"] for c in result["candidates"]} == {"Main", "Main Again"}


def test_get_tag_text_pagination(tags_project) -> None:
    config = Config(project_path=tags_project.path, max_chars=50)
    result = read_tools.get_tag(config, "Jane")
    assert len(result["document"]["text"]) <= 50
    assert result["document"]["next_offset"] == 50
    assert result["truncated"] is True


# --- find_scenes ------------------------------------------------------------------


def test_find_scenes_match(tags_project) -> None:
    result = read_tools.find_scenes(_config(tags_project), pov="Jane")
    assert result["filters"] == {"pov": "Jane"}
    assert [scene["title"] for scene in result["scenes"]] == ["Chapter One"]
    assert result["match_count"] == 1
    assert result["truncated"] is False


def test_find_scenes_requires_filter(tags_project) -> None:
    result = read_tools.find_scenes(_config(tags_project))
    assert "error" in result
    assert "at least one filter" in result["error"]


def test_find_scenes_rejects_blank(tags_project) -> None:
    result = read_tools.find_scenes(_config(tags_project), pov="  ")
    assert "error" in result
    assert "pov" in result["error"]


def test_find_scenes_truncation(tags_project) -> None:
    config = Config(project_path=tags_project.path, max_chars=200)
    result = read_tools.find_scenes(config, char="John")
    assert result["truncated"] is True
    assert len(result["scenes"]) < result["match_count"]
