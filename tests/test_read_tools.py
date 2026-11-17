"""Tests for the read-only MCP tool wrappers (Phase 1 core)."""

from __future__ import annotations

from nw_mcp.config import Config
from nw_mcp.mcp_layer import read_tools

# --- get_project_info ---------------------------------------------------------


def test_info_without_project() -> None:
    result = read_tools.get_project_info(Config.from_environ({}))
    assert result["project"] is None
    assert "NW_PROJECT_PATH" in result["error"]


def test_info_for_non_project_folder(config) -> None:
    result = read_tools.get_project_info(config)
    assert result["project"] is None
    assert "does not look like a novelWriter project" in result["error"]


def test_info_full(make_project, minimal_xml) -> None:
    result = read_tools.get_project_info(Config(project_path=make_project(minimal_xml)))
    assert "error" not in result
    project = result["project"]

    assert project["title"] == "Test Project"
    assert project["author"] == "Tester"
    assert project["file_version"] == "1.6"
    assert project["app_version"] == "26.2.3"
    assert project["word_counts"]["novel_words"] == 100
    assert project["word_counts"]["notes_chars"] == 60
    assert project["targets"]["project"] == 15000
    assert project["targets"]["mode"] == "words"
    assert project["targets"]["daily"] == 1000
    assert project["targets"]["skip_roots_count"] == 1
    assert project["items"]["total"] == 4
    assert project["items"]["documents"] == 2
    assert project["items"]["by_class"] == {"NOVEL": 3, "TRASH": 1}
    assert project["status_labels"] == ["New", "Finished"]
    assert project["importance_labels"] == ["None"]
    assert project["locked_by_novelwriter"] is False


def test_info_reports_lock(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml, lock=True)
    result = read_tools.get_project_info(Config(project_path=path))
    assert result["project"]["locked_by_novelwriter"] is True


def test_info_unsupported_version_is_readable_error(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace('fileVersion="1.6"', 'fileVersion="2.0"')
    result = read_tools.get_project_info(Config(project_path=make_project(xml)))
    assert result["project"] is None
    assert "not supported" in result["error"]
    assert "2.0" in result["error"]


# --- list_tree ------------------------------------------------------------------


def test_tree_nested(make_project, minimal_xml, chapter_one_md) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md})
    result = read_tools.list_tree(Config(project_path=path))

    top_labels = [node["label"] for node in result["tree"]]
    assert top_labels == ["Novel", "Trash"]
    novel = result["tree"][0]
    assert novel["item_class"] == "NOVEL"
    chapter = novel["children"][0]
    assert chapter["label"] == "Chapter One"
    assert chapter["status_label"] == "New"
    assert chapter["children"][0]["label"] == "Scene One"


def test_tree_root_filter(make_project, minimal_xml) -> None:
    result = read_tools.list_tree(
        Config(project_path=make_project(minimal_xml)), root="aaaaaaaaaa111"
    )
    assert [node["label"] for node in result["tree"]] == ["Novel"]


def test_tree_root_invalid_handle(make_project, minimal_xml) -> None:
    result = read_tools.list_tree(Config(project_path=make_project(minimal_xml)), root="nope")
    assert "error" in result


def test_tree_class_filter_flat(make_project, minimal_xml) -> None:
    result = read_tools.list_tree(
        Config(project_path=make_project(minimal_xml)), item_class="novel"
    )
    assert result["item_count"] == 3
    assert all(entry["item_class"] == "NOVEL" for entry in result["tree"])
    assert all("children" not in entry for entry in result["tree"])


# --- get_outline ------------------------------------------------------------------


def test_outline_full(make_project, minimal_xml, chapter_one_md, scene_one_md) -> None:
    path = make_project(
        minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md, "cccccccccc333": scene_one_md}
    )
    result = read_tools.get_outline(Config(project_path=path))

    assert [(entry["title"], entry["level"]) for entry in result["outline"]] == [
        ("Chapter One", 2),
        ("Scene One", 3),
    ]
    chapter = result["outline"][0]
    assert chapter["keywords"]["pov"] == ["Jane"]
    assert chapter["keywords"]["char"] == ["John", "Jane"]
    assert chapter["synopsis"] == "The first chapter."
    assert chapter["root_label"] == "Novel"


def test_outline_level_filter(make_project, minimal_xml, chapter_one_md, scene_one_md) -> None:
    path = make_project(
        minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md, "cccccccccc333": scene_one_md}
    )
    result = read_tools.get_outline(Config(project_path=path), level=3)
    assert [entry["title"] for entry in result["outline"]] == ["Scene One"]


def test_outline_invalid_level(make_project, minimal_xml) -> None:
    result = read_tools.get_outline(Config(project_path=make_project(minimal_xml)), level=9)
    assert "error" in result


def test_outline_root_filter_empty_for_trash(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": "## Chapter\n"})
    result = read_tools.get_outline(Config(project_path=path), root="dddddddddd444")
    assert result["entry_count"] == 0


# --- read_document ------------------------------------------------------------------


def test_read_document_paginates(make_project, minimal_xml, chapter_one_md) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md})
    full_text = read_tools.read_document(Config(project_path=path), handle="bbbbbbbbbb222")["text"]

    config = Config(project_path=path, max_chars=50)
    result = read_tools.read_document(config, handle="bbbbbbbbbb222")
    assert result["truncated"] is True
    assert len(result["text"]) == 50
    joined = result["text"]

    while result["next_offset"] is not None:
        result = read_tools.read_document(
            config, handle="bbbbbbbbbb222", offset=result["next_offset"]
        )
        joined += result["text"]

    assert joined == full_text


def test_read_document_by_title(make_project, minimal_xml, chapter_one_md) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md})
    result = read_tools.read_document(Config(project_path=path), title="chapter one")
    assert result["handle"] == "bbbbbbbbbb222"
    assert result["label"] == "Chapter One"
    assert result["next_offset"] is None


def test_read_document_ambiguous_title(make_project, minimal_xml, chapter_one_md) -> None:
    xml = minimal_xml.replace(
        '<item handle="dddddddddd444"',
        '<item handle="eeeeeeeeee555" parent="aaaaaaaaaa111" root="aaaaaaaaaa111" '
        'order="9" type="FILE" class="NOVEL" layout="DOCUMENT">'
        '<meta heading="H2" /><name active="yes">Chapter One</name></item>'
        '<item handle="dddddddddd444"',
    )
    path = make_project(xml, docs={"bbbbbbbbbb222": chapter_one_md})
    result = read_tools.read_document(Config(project_path=path), title="Chapter One")
    assert "multiple documents" in result["error"]
    assert "bbbbbbbbbb222" in result["error"]


def test_read_document_not_found(make_project, minimal_xml) -> None:
    config = Config(project_path=make_project(minimal_xml))
    assert "No project item" in read_tools.read_document(config, handle="fffffffffffff")["error"]
    assert "No document titled" in read_tools.read_document(config, title="Nope")["error"]


def test_read_document_argument_errors(make_project, minimal_xml) -> None:
    config = Config(project_path=make_project(minimal_xml))
    assert "error" in read_tools.read_document(config)
    assert "error" in read_tools.read_document(config, handle="zzz")
    assert "error" in read_tools.read_document(config, handle="aaaaaaaaaa111")  # a ROOT
    assert "error" in read_tools.read_document(config, title="Novel", offset=-1)


# --- read_section ---------------------------------------------------------------------


def test_read_section_default_first(make_project, minimal_xml, chapter_one_md) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md})
    result = read_tools.read_section(Config(project_path=path), handle="bbbbbbbbbb222")

    assert result["heading"]["title"] == "Chapter One"
    assert result["heading"]["level"] == 2
    assert result["text"].startswith("## Chapter One")
    assert "%Synopsis: The first chapter." in result["text"]
    assert result["word_count"] == 8  # prose only, heading/keywords/comments excluded


def test_read_section_by_heading(make_project, minimal_xml) -> None:
    doc = (
        "## Chapter One\n\nbody one\n\n### Scene X\n\nscene x body\n\n### Scene Y\n\nscene y body\n"
    )
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": doc})
    config = Config(project_path=path)

    exact = read_tools.read_section(config, handle="bbbbbbbbbb222", heading="Scene Y")
    assert exact["heading"]["title"] == "Scene Y"
    assert "scene y body" in exact["text"]

    substring = read_tools.read_section(config, handle="bbbbbbbbbb222", heading="scene")
    assert "matches multiple sections" in substring["error"]

    miss = read_tools.read_section(config, handle="bbbbbbbbbb222", heading="Nope")
    assert "No section matching" in miss["error"]
    assert "Scene X" in miss["error"]  # lists available headings


def test_read_section_no_headings(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": "plain text only\n"})
    result = read_tools.read_section(Config(project_path=path), handle="bbbbbbbbbb222")
    assert "no heading sections" in result["error"]


# --- search_text ------------------------------------------------------------------------


def test_search_basic(make_project, minimal_xml, chapter_one_md) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md})
    result = read_tools.search_text(Config(project_path=path), query="Jane")

    assert result["total_matches"] >= 2  # @pov and @char lines
    match = result["matches"][0]
    assert match["handle"] == "bbbbbbbbbb222"
    assert match["heading"] == "Chapter One"
    assert match["line_number"] >= 1


TRASH_ITEM_XML = (
    '<item handle="eeeeeeeeee666" parent="dddddddddd444" root="dddddddddd444" '
    'order="0" type="FILE" class="TRASH" layout="DOCUMENT">'
    '<meta heading="H3" /><name active="yes">Delete Me!</name></item>'
)


def test_search_excludes_trash(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace("</content>", TRASH_ITEM_XML + "</content>")
    docs = {"eeeeeeeeee666": "### Delete Me!\n\nzebra magic\n"}
    result = read_tools.search_text(
        Config(project_path=make_project(xml, docs=docs)), query="zebra"
    )
    assert result["total_matches"] == 0


def test_search_archive_follows_config(make_project, minimal_xml) -> None:
    injected = minimal_xml.replace("</content>", TRASH_ITEM_XML + "</content>")
    xml = injected.replace('class="TRASH"', 'class="ARCHIVE"')
    docs = {"eeeeeeeeee666": "### Old File\n\nzebra archived\n"}

    off = read_tools.search_text(Config(project_path=make_project(xml, docs=docs)), query="zebra")
    assert off["total_matches"] == 0

    on = read_tools.search_text(
        Config(project_path=make_project(xml, docs=docs), include_archive=True), query="zebra"
    )
    assert on["total_matches"] == 1


def test_search_regex(make_project, minimal_xml, chapter_one_md) -> None:
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": chapter_one_md})
    result = read_tools.search_text(Config(project_path=path), query=r"J[oa]hn", regex=True)
    assert result["total_matches"] == 1  # @char: John, Jane
    assert "John" in result["matches"][0]["snippet"]


def test_search_invalid_regex_and_empty_query(make_project, minimal_xml) -> None:
    config = Config(project_path=make_project(minimal_xml))
    assert (
        "Invalid regular expression"
        in read_tools.search_text(config, query="([", regex=True)["error"]
    )
    assert "must not be empty" in read_tools.search_text(config, query="  ")["error"]


def test_search_max_results_and_truncation(make_project, minimal_xml) -> None:
    doc = "### Scene\n\nneedle here\nneedle again\nneedle three\nneedle four\n"
    path = make_project(minimal_xml, docs={"bbbbbbbbbb222": doc})
    result = read_tools.search_text(Config(project_path=path), query="needle", max_results=2)

    assert result["total_matches"] == 4
    assert len(result["matches"]) == 2
    assert result["truncated"] is True
