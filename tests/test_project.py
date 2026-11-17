"""Tests for the project access layer (storage.project)."""

from __future__ import annotations

from pathlib import Path

import pytest

from nw_mcp.errors import (
    InvalidHandleError,
    ItemNotFoundError,
    NotAProjectError,
    ProjectNotConfiguredError,
)
from nw_mcp.storage.project import Project


def test_unconfigured_path_raises() -> None:
    with pytest.raises(ProjectNotConfiguredError):
        Project(None)


def test_not_a_project_raises(tmp_path: Path) -> None:
    with pytest.raises(NotAProjectError):
        Project(tmp_path).load()


def test_load_parses_and_caches(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml)
    project = Project(path)

    parsed = project.load()
    assert parsed.meta.name == "Test Project"
    assert project.load() is parsed  # cached within the instance


def test_item_lookup(make_project, minimal_xml) -> None:
    project = Project(make_project(minimal_xml))

    chapter = project.item("bbbbbbbbbb222")
    assert chapter.name == "Chapter One"

    with pytest.raises(ItemNotFoundError):
        project.item("fffffffffffff")
    with pytest.raises(InvalidHandleError):
        project.item("nope")


def test_roots_and_children_in_physical_order(make_project, minimal_xml) -> None:
    project = Project(make_project(minimal_xml))

    roots = project.roots()
    assert [r.name for r in roots] == ["Novel", "Trash"]

    children = project.children("aaaaaaaaaa111")
    assert [c.handle for c in children] == ["bbbbbbbbbb222"]


def test_document_resolution_md_first(make_project, minimal_xml, tmp_path: Path) -> None:
    project = Project(make_project(minimal_xml, docs={"bbbbbbbbbb222": "## Chapter One\n"}))

    doc = project.document("bbbbbbbbbb222")
    assert doc.handle == "bbbbbbbbbb222"
    assert doc.body_lines[0] == "## Chapter One"

    assert project.document_path("fffffffffffff") is None
    empty = project.document("fffffffffffff")
    assert empty.sections == ()
    assert empty.body_lines == ()


def test_document_nwd_legacy_fallback(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml)
    legacy = path / "content" / "bbbbbbbbbb222.nwd"
    legacy.write_text("## Legacy\n", encoding="utf-8")
    project = Project(path)

    assert project.document_path("bbbbbbbbbb222") == legacy
    assert project.document("bbbbbbbbbb222").body_lines[0] == "## Legacy"


def test_label_resolution(make_project, minimal_xml) -> None:
    project = Project(make_project(minimal_xml))

    assert project.status_label("sf12341") == "New"
    assert project.status_label("s78ea90") == "Finished"
    assert project.status_label("szzzzzz") is None
    assert project.importance_label("ia857f0") == "None"
    assert project.importance_label(None) is None


def test_locked_flag(make_project, minimal_xml) -> None:
    path = make_project(minimal_xml, lock=False)
    project = Project(path)
    assert project.locked is False

    locked = Project(make_project(minimal_xml, lock=True))
    assert locked.locked is True
