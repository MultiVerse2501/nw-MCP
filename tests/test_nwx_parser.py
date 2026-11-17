"""Tests for the nwProject.nwx parser (storage.nwx)."""

from __future__ import annotations

from pathlib import Path

import pytest

from nw_mcp.errors import ProjectParseError, UnsupportedVersionError
from nw_mcp.storage.nwx import parse_project_file


def test_parse_valid_minimal(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml)
    parsed = parse_project_file(path / "nwProject.nwx")

    assert parsed.meta.file_version == "1.6"
    assert parsed.meta.file_revision == 0
    assert parsed.meta.app_version == "26.2.3"
    assert parsed.meta.project_id == "11111111-1111-1111-1111-111111111111"
    assert parsed.meta.name == "Test Project"
    assert parsed.meta.author == "Tester"
    assert parsed.meta.save_count == 3
    assert parsed.meta.index_revision == 5


def test_parse_labels_and_settings(make_project, minimal_xml) -> None:
    parsed = parse_project_file(Path(make_project(minimal_xml), "nwProject.nwx"))

    assert [label.label for label in parsed.status_labels] == ["New", "Finished"]
    assert parsed.status_labels[0].key == "sf12341"
    assert parsed.status_labels[0].color == "#969896"
    assert parsed.status_labels[0].shape == "STAR"
    assert [label.label for label in parsed.importance_labels] == ["None"]
    assert parsed.auto_replace == {"A": "B"}


def test_parse_targets(make_project, minimal_xml) -> None:
    parsed = parse_project_file(Path(make_project(minimal_xml), "nwProject.nwx"))

    assert parsed.project_target == 15000
    assert parsed.project_target_mode == "words"
    assert parsed.daily_target == 1000
    assert parsed.target_skip_roots == ("aaaaaaaaaa111",)


def test_parse_word_counts(make_project, minimal_xml) -> None:
    parsed = parse_project_file(Path(make_project(minimal_xml), "nwProject.nwx"))

    assert parsed.novel_words == 100
    assert parsed.notes_words == 10
    assert parsed.novel_chars == 600
    assert parsed.notes_chars == 60


def test_items_physical_order_and_normalization(make_project, minimal_xml) -> None:
    parsed = parse_project_file(Path(make_project(minimal_xml), "nwProject.nwx"))

    handles = [item.handle for item in parsed.items]
    assert handles == ["aaaaaaaaaa111", "bbbbbbbbbb222", "cccccccccc333", "dddddddddd444"]

    # Item c has no root/class attributes: root computed, class inherited.
    scene = parsed.items[2]
    assert scene.root == "aaaaaaaaaa111"
    assert scene.item_class == "NOVEL"
    assert scene.active is False
    assert scene.meta is not None
    assert scene.meta.heading == "H3"

    chapter = parsed.items[1]
    assert chapter.status == "sf12341"
    assert chapter.active is True
    assert chapter.meta is not None
    assert chapter.meta.word_count == 10


def test_unsupported_version_refused(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace('fileVersion="1.6"', 'fileVersion="2.0"')
    with pytest.raises(UnsupportedVersionError, match=r"2\.0"):
        parse_project_file(Path(make_project(xml), "nwProject.nwx"))


def test_missing_file_version_refused(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace(' fileVersion="1.6"', "")
    with pytest.raises(ProjectParseError, match="fileVersion"):
        parse_project_file(Path(make_project(xml), "nwProject.nwx"))


def test_wrong_root_tag_refused(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace("<novelWriterXML", "<somethingElse", 1).replace(
        "</novelWriterXML>", "</somethingElse>"
    )
    with pytest.raises(ProjectParseError, match="root element"):
        parse_project_file(Path(make_project(xml), "nwProject.nwx"))


def test_malformed_xml_refused(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml)
    nwx = path / "nwProject.nwx"
    nwx.write_text("<novelWriterXML><unclosed>", encoding="utf-8")
    with pytest.raises(ProjectParseError, match="not valid XML"):
        parse_project_file(nwx)


def test_entity_attack_refused(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace(
        "<novelWriterXML",
        "<!DOCTYPE novelWriterXML [<!ENTITY a 'AAAA'>]><novelWriterXML",
        1,
    ).replace("<name>Test Project</name>", "<name>&a;</name>", 1)
    with pytest.raises(ProjectParseError):
        parse_project_file(Path(make_project(xml), "nwProject.nwx"))


def test_invalid_handle_refused(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace('handle="bbbbbbbbbb222"', 'handle="not-a-handle"')
    with pytest.raises(ProjectParseError, match="handle"):
        parse_project_file(Path(make_project(xml), "nwProject.nwx"))


def test_parent_cycle_refused(make_project, minimal_xml) -> None:
    xml = minimal_xml.replace(
        '<item handle="cccccccccc333" parent="bbbbbbbbbb222"',
        '<item handle="cccccccccc333" parent="dddddddddd444"',
    ).replace(
        '<item handle="dddddddddd444" parent="None"',
        '<item handle="dddddddddd444" parent="cccccccccc333"',
    )
    with pytest.raises(ProjectParseError, match=r"[Cc]ycle"):
        parse_project_file(Path(make_project(xml), "nwProject.nwx"))


def test_missing_content_node_ok(make_project, minimal_xml) -> None:
    xml = minimal_xml.split("<content")[0] + "</novelWriterXML>"
    parsed = parse_project_file(Path(make_project(xml), "nwProject.nwx"))
    assert parsed.items == ()
    assert parsed.novel_words is None
