"""Unit tests for the Phase 3 analysis functions and MCP wrappers.

Expected values come from the synthetic analysis project in conftest.py
(word counts chosen for exact prose-only assertions) and from the Phase 2
tags project (mention handling, duplicate tags, Archive scoping).
"""

from __future__ import annotations

import pytest

from nw_mcp.config import Config
from nw_mcp.domain import analysis
from nw_mcp.errors import TagNotFoundError
from nw_mcp.mcp_layer import analysis_tools, prompts
from nw_mcp.storage.project import Project

# --- continuity report ---------------------------------------------------------


def test_continuity_reports_gaps(analysis_project: Project) -> None:
    report = analysis.continuity_report(analysis_project)

    assert set(report["undefined_references"]) == {"pov", "char", "mention"}
    assert report["undefined_count"] == 3
    stranger = report["undefined_references"]["pov"][0]
    assert (stranger["tag"], stranger["label"]) == ("Stranger", "Chapter One")
    john = report["undefined_references"]["char"][0]
    assert (john["tag"], john["label"], john["heading"]["title"]) == (
        "John",
        "Chapter One",
        "Scene One",
    )
    atlantis = report["undefined_references"]["mention"][0]
    assert (atlantis["tag"], atlantis["label"]) == ("Atlantis", "Jane Smith")

    assert [tag["tag"] for tag in report["unused_tags"]] == ["ghost"]  # Quest IS referenced
    assert report["duplicate_count"] == 0

    assert [entry["title"] for entry in report["headings_without_pov"]] == [
        "Scene One",
        "Scene Two",
    ]
    assert [entry["title"] for entry in report["missing_synopses"]] == [
        "Scene One",
        "Scene Two",
        "Other",
    ]
    assert report["outline_entries"] == 4


def test_continuity_archive_scoping(tags_project: Project) -> None:
    report = analysis.continuity_report(tags_project)
    assert "archived" not in {tag["tag"] for tag in report["unused_tags"]}

    report = analysis.continuity_report(tags_project, include_archive=True)
    assert "archived" in {tag["tag"] for tag in report["unused_tags"]}


def test_continuity_reports_duplicate_tags(tags_project: Project) -> None:
    report = analysis.continuity_report(tags_project)
    assert [(dup["tag"], len(dup["definitions"])) for dup in report["duplicate_tags"]] == [
        ("main", 2)
    ]


# --- character timeline ----------------------------------------------------------


def test_timeline_story_order_and_roles(analysis_project: Project) -> None:
    timeline = analysis.character_timeline(analysis_project, "jane")

    assert timeline["ambiguous"] is False
    assert timeline["display_name"] == "Jane Smith"
    assert [entry["title"] for entry in timeline["appearances"]] == [
        "Chapter One",
        "Scene One",
        "Other",
    ]
    first = timeline["appearances"][0]
    assert first["roles"] == ["pov"]  # the @plot: Quest ref belongs to the Quest tag
    assert first["locations"] == ["Earth"]
    assert first["plots"] == ["Quest"]
    assert first["word_count"] == 7
    assert timeline["appearances"][1]["roles"] == ["focus"]
    assert timeline["appearances"][1]["word_count"] == 3
    assert timeline["summary"] == {
        "appearances": 3,
        "roles": {"focus": 1, "pov": 2},
        "locations": ["Earth"],
    }


def test_timeline_include_mentions_flag(tags_project: Project) -> None:
    full = analysis.character_timeline(tags_project, "Jane", include_mentions=True)
    assert [entry["roles"] for entry in full["appearances"]] == [
        ["pov"],
        ["mention"],
        ["char"],
    ]

    presence = analysis.character_timeline(tags_project, "Jane", include_mentions=False)
    assert [entry["roles"] for entry in presence["appearances"]] == [["pov"], ["char"]]


def test_timeline_unknown_tag_raises(analysis_project: Project) -> None:
    with pytest.raises(TagNotFoundError):
        analysis.character_timeline(analysis_project, "Nobody")


def test_timeline_ambiguous_tag(tags_project: Project) -> None:
    timeline = analysis.character_timeline(tags_project, "MAIN")
    assert timeline["ambiguous"] is True
    assert len(timeline["candidates"]) == 2
    assert timeline["appearances"] == []


# --- POV distribution --------------------------------------------------------------


def test_pov_distribution_groups_and_chapter_spread(analysis_project: Project) -> None:
    dist = analysis.pov_distribution(analysis_project)

    assert [pov["tag"] for pov in dist["povs"]] == ["jane", "stranger"]  # first-appearance order
    jane, stranger = dist["povs"]
    assert jane["display_name"] == "Jane Smith" and jane["category"] == "CHARACTER"
    assert (jane["entries"], jane["word_count"]) == (2, 11)
    assert jane["chapters"] == ["Chapter One"]  # "Other" is a partition, not a chapter
    assert jane["levels"] == {"1": 1, "2": 1}
    # An undefined POV value is still grouped, without display metadata.
    assert stranger["display_name"] is None and stranger["category"] is None
    assert (stranger["entries"], stranger["word_count"]) == (1, 7)
    assert [entry["title"] for entry in dist["headings_without_pov"]] == ["Scene One", "Scene Two"]
    assert dist["summary"]["entries_with_pov"] == 2  # headings, not @pov values


def test_pov_distribution_on_tags_project(tags_project: Project) -> None:
    dist = analysis.pov_distribution(tags_project)
    assert [pov["tag"] for pov in dist["povs"]] == ["jane", "john"]
    john = dist["povs"][1]
    assert (john["entries"], john["word_count"]) == (1, 3)  # Scene One @pov: John


# --- word-count report ---------------------------------------------------------------


def test_word_count_report_totals_and_target(analysis_project_path) -> None:
    project = Project(analysis_project_path)
    report = analysis.word_count_report(project)

    assert report["computed"]["novel_words"] == 19  # 15 + 4, prose only
    assert report["computed"]["notes_words"] == 9  # Jane 2 + Ghost 2 + Quest 3 + Earth 2
    assert report["computed"]["documents"] == 6
    assert report["recorded"]["novel_words"] == 19  # from the fixture XML
    assert report["recorded"]["notes_words"] == 9

    assert report["target"]["novel_words_toward_target"] == 15  # 19 minus skipped root
    assert report["target"]["project_target"] == 5000
    assert report["target"]["percent"] == 0.3
    assert report["target"]["remaining"] == 4985
    assert report["skip_roots"] == [{"handle": "cccccccccc333", "label": "Skip Root"}]

    roots = {root["label"]: root for root in report["by_root"]}
    assert roots["Novel"]["novel_words"] == 15
    assert roots["Skip Root"]["skipped"] is True and roots["Skip Root"]["novel_words"] == 4
    assert roots["Characters"]["notes_words"] == 4
    assert roots["Plot"]["notes_words"] == 3
    assert roots["Locations"]["notes_words"] == 2

    statuses = {status["status"]: status for status in report["by_status"]}
    assert statuses["New"]["novel_words"] == 15
    assert statuses["Finished"]["novel_words"] == 4
    assert statuses["(none)"]["notes_words"] == 9

    assert report["outline_word_sum"] == 19
    assert report["unsectioned_novel_words"] == 0


def test_word_count_report_unset_target_reports_null_progress(make_project, minimal_xml) -> None:
    """``projectTarget`` 0 is what novelWriter stores for 'no target set':
    percent and remaining then stay null instead of turning negative."""
    project_path = make_project(minimal_xml.replace(">15000<", ">0<"))
    report = analysis.word_count_report(Project(project_path))

    assert report["target"]["project_target"] == 0
    assert report["target"]["percent"] is None
    assert report["target"]["remaining"] is None


def test_word_count_report_outline_rollups(analysis_project: Project) -> None:
    report = analysis.word_count_report(analysis_project)
    rows = {row["title"]: row for row in report["outline"]}

    chapter = rows["Chapter One"]
    assert (chapter["own_words"], chapter["total_words"]) == (7, 15)  # + Scene One + Scene Two
    assert chapter["chapter"] == "Chapter One" and chapter["partition"] is None
    assert rows["Scene One"]["own_words"] == 3
    other = rows["Other"]
    assert (other["own_words"], other["total_words"]) == (4, 4)
    assert other["partition"] == "Other" and other["chapter"] is None


# --- MCP tool wrappers -----------------------------------------------------------------


def test_analysis_tools_on_synthetic(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)

    audit = analysis_tools.continuity_report(config)
    assert audit["unused_count"] == 1 and audit["undefined_count"] == 3
    assert audit["truncated"] is False

    timeline = analysis_tools.character_timeline(config, "JANE")
    assert timeline["appearance_count"] == 3 and timeline["truncated"] is False

    unknown = analysis_tools.character_timeline(config, "Nobody")
    assert "error" in unknown and "Nobody" in unknown["error"]

    dist = analysis_tools.pov_distribution(config)
    assert dist["summary"]["pov_characters"] == 2

    counts = analysis_tools.word_count_report(config)
    assert counts["computed"]["novel_words"] == 19
    assert counts["target"]["percent"] == 0.3


def test_analysis_tools_require_tag(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    assert "error" in analysis_tools.character_timeline(config, "  ")


# --- prompts ----------------------------------------------------------------------------


def test_check_continuity_prompt(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.check_continuity(config, "jane")

    assert "Jane Smith" in text  # display name and note excerpt
    assert "Chapter One" in text and "Quest" in text  # story-order JSON
    assert "story order" in text and "@mention" in text  # instructions


def test_check_continuity_prompt_unknown_tag(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.check_continuity(config, "Nobody")
    assert "list_tags" in text


def test_summarize_chapter_prompt(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.summarize_chapter(config, "chapter one")

    assert "Chapter synopsis." in text
    assert "Scene one body." in text and "Scene two body text here." in text
    assert '"pov": ["Jane", "Stranger"]' in text


def test_summarize_chapter_prompt_truncates(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path, max_chars=100)
    text = prompts.summarize_chapter(config, "Chapter One")
    assert "[truncated]" in text or "[omitted" in text


def test_summarize_chapter_prompt_unknown_chapter(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.summarize_chapter(config, "No Such Chapter")
    assert "Chapter One" in text  # lists available headings
    assert "get_outline" in text


def test_summarize_chapter_prompt_scene_level(analysis_project_path) -> None:
    """Any outline level is summarizable; siblings are not mistaken for children."""
    config = Config(project_path=analysis_project_path)
    text = prompts.summarize_chapter(config, "Scene One")
    assert "level 3" in text
    assert "Scene one body." in text  # the scene's own prose
    assert "Scene two body text here." not in text  # sibling scene, not a child


def test_summarize_chapter_prompt_ambiguous_scene(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.summarize_chapter(config, "Scene")
    assert "matches several headings" in text
    assert "Scene One" in text and "Scene Two" in text


def test_review_pacing_prompt(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.review_pacing(config)
    assert '"jane"' in text and "headings_without_pov" in text


def test_find_plot_threads_prompt_happy_path(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.find_plot_threads(config, "Quest")
    assert "Chapter One" in text and "gaps" in text


def test_find_plot_threads_prompt_unknown(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.find_plot_threads(config, "Nothing")
    assert "quest" in text  # lists the plot tags that exist


def test_find_plot_threads_prompt_ambiguous(tags_project_path) -> None:
    config = Config(project_path=tags_project_path)
    text = prompts.find_plot_threads(config, "Main")
    assert "more than once" in text


def test_find_plot_threads_prompt_no_plot_tags(analysis_project_path) -> None:
    config = Config(project_path=analysis_project_path)
    text = prompts.find_plot_threads(config, "  ")
    assert "list_tags" in text
