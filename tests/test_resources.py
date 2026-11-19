"""Tests for the MCP resources (Phase 2): JSON payloads, error convention."""

from __future__ import annotations

import json

from nw_mcp.config import Config
from nw_mcp.mcp_layer import resources


def _config(project) -> Config:
    return Config(project_path=project.path)


def test_project_resource(tags_project) -> None:
    payload = json.loads(resources.project_resource(_config(tags_project)))
    assert payload["project"]["title"] == "Tag Project"
    assert payload["server"]["allow_write"] is False


def test_outline_resource(tags_project) -> None:
    payload = json.loads(resources.outline_resource(_config(tags_project)))
    titles = [entry["title"] for entry in payload["outline"]]
    assert "Chapter One" in titles


def test_tags_resource(tags_project) -> None:
    payload = json.loads(resources.tags_resource(_config(tags_project)))
    assert set(payload["tags"]) == {"CHARACTER", "WORLD", "PLOT", "NOVEL"}


def test_document_resource(tags_project) -> None:
    payload = json.loads(resources.document_resource(_config(tags_project), "dddddddddd444"))
    assert payload["handle"] == "dddddddddd444"
    assert payload["label"] == "Jane Smith"
    assert "@tag: Jane | Jane Smith" in payload["text"]


def test_document_resource_invalid_handle(tags_project) -> None:
    payload = json.loads(resources.document_resource(_config(tags_project), "not-a-handle"))
    assert "error" in payload
    assert "13 hexadecimal characters" in payload["error"]


def test_document_resource_non_document(tags_project) -> None:
    # A ROOT handle is valid hex but not a document.
    payload = json.loads(resources.document_resource(_config(tags_project), "9999999999999"))
    assert "error" in payload
