"""Tests for the content document parser (storage.documents)."""

from __future__ import annotations

from pathlib import Path

from nw_mcp.storage.documents import parse_document


def write_doc(tmp_path: Path, handle: str, text: str) -> Path:
    path = tmp_path / f"{handle}.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_front_matter_parsed(tmp_path: Path, chapter_one_md: str) -> None:
    doc = parse_document(write_doc(tmp_path, "bbbbbbbbbb222", chapter_one_md), "bbbbbbbbbb222")

    fm = doc.front_matter
    assert fm is not None
    assert fm.name == "Chapter One"
    assert fm.parent == "aaaaaaaaaa111"
    assert fm.handle == "bbbbbbbbbb222"
    assert fm.item_class == "NOVEL"
    assert fm.layout == "DOCUMENT"
    assert fm.text_hash == "abc123"
    assert fm.updated_date == "2026-01-01 00:00:00"


def test_front_matter_absent(tmp_path: Path, chapter_one_md: str, scene_one_md: str) -> None:
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", scene_one_md), "cccccccccc333")
    assert doc.front_matter is None
    assert doc.body_lines[0].startswith("### Scene One")


def test_unterminated_front_matter_is_body(tmp_path: Path, scene_one_md: str) -> None:
    text = '+++\nname = "Broken"\n'
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", text), "cccccccccc333")
    assert doc.front_matter is None
    assert doc.body_lines == ("+++", 'name = "Broken"')


def test_sections_split_on_headings(tmp_path: Path) -> None:
    text = (
        "## Chapter One\n"
        "\n"
        "Intro text.\n"
        "\n"
        "### Scene A\n"
        "\n"
        "Scene A text.\n"
        "\n"
        "#### Section A1\n"
        "\n"
        "Section text.\n"
    )
    doc = parse_document(write_doc(tmp_path, "bbbbbbbbbb222", text), "bbbbbbbbbb222")

    assert [s.heading.title for s in doc.sections if s.heading] == [
        "Chapter One",
        "Scene A",
        "Section A1",
    ]
    levels = [s.heading.level for s in doc.sections if s.heading]
    assert levels == [2, 3, 4]

    # start_line slices reconstruct the file body
    starts = [s.start_line for s in doc.sections] + [len(doc.body_lines)]
    joined = "\n".join(doc.body_lines)
    for i, _section in enumerate(doc.sections):
        sliced = "\n".join(doc.body_lines[starts[i] : starts[i + 1]])
        assert sliced in joined


def test_heading_marker(tmp_path: Path, scene_one_md: str) -> None:
    text = "###! More Scenes\n\nbody\n"
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", text), "cccccccccc333")
    heading = doc.sections[0].heading
    assert heading is not None
    assert heading.level == 3
    assert heading.marker is True
    assert heading.title == "More Scenes"


def test_keywords_attach_to_their_section(tmp_path: Path, chapter_one_md: str) -> None:
    doc = parse_document(write_doc(tmp_path, "bbbbbbbbbb222", chapter_one_md), "bbbbbbbbbb222")

    assert len(doc.sections) == 1
    section = doc.sections[0]
    assert section.heading is not None
    assert section.heading.title == "Chapter One"
    assert section.keywords["pov"] == ("Jane",)
    assert section.keywords["char"] == ("John", "Jane")


def test_keywords_multivalued_and_empty_skipped(tmp_path: Path, scene_one_md: str) -> None:
    text = "### Scene\n\n@char: A, , B ,\n@empty:\n"
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", text), "cccccccccc333")
    section = doc.sections[0]
    assert section.keywords["char"] == ("A", "B")
    assert "empty" not in section.keywords


def test_typed_and_plain_comments(tmp_path: Path, scene_one_md: str) -> None:
    text = "### Scene\n\n%Synopsis: The synopsis.\n%Footnote.f4xr5: A note.\n% plain remark\n"
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", text), "cccccccccc333")
    comments = doc.sections[0].comments

    assert comments[0].class_ == "Synopsis"
    assert comments[0].key is None
    assert comments[0].text == "The synopsis."
    assert comments[1].class_ == "Footnote"
    assert comments[1].key == "f4xr5"
    assert comments[2].class_ is None
    assert comments[2].text == "plain remark"


def test_leading_text_before_first_heading(tmp_path: Path, scene_one_md: str) -> None:
    text = "Just a line.\n@mention: Space\n\n### Later\n"
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", text), "cccccccccc333")

    assert len(doc.sections) == 2
    first = doc.sections[0]
    assert first.heading is None
    assert first.keywords["mention"] == ("Space",)
    assert doc.sections[1].heading is not None
    assert doc.sections[1].heading.title == "Later"


def test_empty_document(tmp_path: Path, scene_one_md: str) -> None:
    doc = parse_document(write_doc(tmp_path, "cccccccccc333", ""), "cccccccccc333")
    assert doc.sections == ()
    assert doc.body_lines == ()


def test_sample_document_from_real_project(
    tmp_path: Path, chapter_one_md: str, scene_one_md: str
) -> None:
    doc = parse_document(write_doc(tmp_path, "636b6aa9b697b", chapter_one_md), "636b6aa9b697b")
    section = doc.sections[0]
    assert section.keywords["pov"] == ("Jane",)
    comments = {c.class_: c for c in section.comments if c.class_}
    assert comments["Synopsis"].text == "The first chapter."
