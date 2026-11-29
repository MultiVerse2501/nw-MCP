"""MCP prompts (Phase 3): prebuilt analysis requests.

Each prompt gathers the data for one analysis task (via the Phase 3
domain reports) and wraps it in instructions, so a client only supplies
a tag or chapter name and gets a ready-to-run request. All are
analysis-focused; no "write the next scene" prompts ship by default
(project plan, section 6.5): this server is an analysis assistant, not
an AI co-writer.

Expected input problems (unknown tag, ambiguous chapter) are returned as
prompt text with a next step rather than raised, so the calling model
can self-correct; only unexpected failures propagate.
"""

from __future__ import annotations

import json
from typing import Any

from nw_mcp.config import Config
from nw_mcp.domain import analysis as analysis_domain
from nw_mcp.domain.outline import OutlineEntry, build_outline
from nw_mcp.domain.tags import build_tag_index
from nw_mcp.errors import NwMcpError
from nw_mcp.storage.documents import section_body_lines
from nw_mcp.storage.project import Project

_NOTE_CHARS = 1500  # defining-note excerpt inside check_continuity


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)


def _project(config: Config) -> Project:
    return Project(config.project_path)


# --- check_continuity ------------------------------------------------------------


def check_continuity(config: Config, tag: str) -> str:
    """Check a character or location for consistency across scenes."""
    if not tag or not tag.strip():
        return "Provide the tag to check, e.g. 'Jane'. Use list_tags to see defined tags."

    try:
        project = _project(config)
        timeline = analysis_domain.character_timeline(
            project, tag, include_mentions=True, include_archive=config.include_archive
        )
    except NwMcpError as exc:
        return (
            f"Cannot check continuity for tag '{tag}': {exc} "
            "Run list_tags first to see the tags this project defines."
        )

    if timeline.get("ambiguous"):
        candidates = _json(timeline["candidates"])
        return (
            f"Tag '{tag}' is defined more than once; disambiguate first.\n"
            f"Candidates: {candidates}\n"
            "Ask the user which definition to check, or re-run with a more "
            "specific tag name."
        )

    note = ""
    definition = timeline["definition"]
    doc = project.document(definition["handle"])
    if doc.body_lines:
        note = "\n".join(doc.body_lines)[:_NOTE_CHARS]

    data = _json(timeline)
    return (
        f"Check the continuity of {timeline.get('display_name') or tag!r} "
        f"(tag '{timeline['tag']}', category {timeline['category']}) across the project.\n\n"
        f"Defining note (excerpt):\n{note}\n\n"
        f"Appearances in story order (JSON):\n{data}\n\n"
        "Instructions:\n"
        "- Walk the appearances in order and check for contradictions with the "
        "defining note and among the scenes: who is present (@pov/@focus/@char) "
        "versus only mentioned (@mention), where they are (@location), and any "
        "plot lines (@plot) they touch.\n"
        "- Flag impossible sequences (e.g. a character in two places in "
        "consecutive scenes without travel), names or spellings that differ "
        "between note and scenes, and scenes where the character is present "
        "but silently disappears mid-scene if the text shows that.\n"
        "- @mention means 'talked about, not present' -- do not count it as an "
        "appearance, but do check that what is said matches the note.\n"
        "- Report findings as a short list: scene -> issue. If nothing "
        "contradicts, say so explicitly. Read a scene with read_section only "
        "when the metadata alone cannot decide."
    )


# --- summarize_chapter --------------------------------------------------------------


def summarize_chapter(config: Config, chapter: str) -> str:
    """Summarize an outline heading (chapter, scene, or section) from its
    synopses and texts."""
    if not chapter or not chapter.strip():
        return "Provide the chapter title (or document label) to summarize."

    try:
        project = _project(config)
        outline = build_outline(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return f"Cannot read the project: {exc}"

    needle = chapter.strip().casefold()

    def _collapse_by_document(entries: list[OutlineEntry]) -> list[OutlineEntry]:
        """Keep one hit per document (its top outline entry), preserving order.

        A document label names the whole document, not each heading in it,
        so a multi-heading document must not turn into several candidates.
        """
        seen: dict[str, OutlineEntry] = {}
        for entry in entries:
            seen.setdefault(entry.handle, entry)
        return list(seen.values())

    chosen: OutlineEntry | None = None
    for collapse_by_doc, matcher in (
        (False, lambda e: needle == e.title.casefold()),
        (True, lambda e: needle == e.label.casefold()),
        (False, lambda e: needle in e.title.casefold()),
        (True, lambda e: needle in e.label.casefold()),
    ):
        hits = [entry for entry in outline if matcher(entry)]
        if collapse_by_doc:
            hits = _collapse_by_document(hits)
        if not hits:
            continue
        if len(hits) > 1:
            titles = ", ".join(f"'{entry.title}' ({entry.label})" for entry in hits)
            return f"'{chapter}' matches several headings: {titles}. Re-run with the exact title."
        chosen = hits[0]
        break

    if chosen is None:
        available = ", ".join(dict.fromkeys(f"'{entry.title}'" for entry in outline))
        return (
            f"No chapter or scene titled '{chapter}'. Headings in this project: "
            f"{available}. Any outline level matches (chapters, scenes, sections); "
            "use get_outline to see the full structure."
        )
    index = outline.index(chosen)
    budget = config.max_chars

    chapter_text, used = _fit(_section_prose(project, chosen), budget)
    budget -= used

    scenes: list[dict[str, Any]] = []
    for entry in outline[index + 1 :]:
        if entry.level <= chosen.level:
            break
        text, used = _fit(_section_prose(project, entry), budget)
        budget -= used
        scenes.append(
            {
                "title": entry.title,
                "label": entry.label,
                "level": entry.level,
                "pov": list(entry.keywords.get("pov", ())),
                "locations": list(entry.keywords.get("location", ())),
                "characters": list(entry.keywords.get("char", ())),
                "synopsis": entry.synopsis,
                "words": entry.word_count,
                "text": text,
            }
        )

    data = _json(
        {
            "chapter": {
                "title": chosen.title,
                "label": chosen.label,
                "pov": list(chosen.keywords.get("pov", ())),
                "locations": list(chosen.keywords.get("location", ())),
                "characters": list(chosen.keywords.get("char", ())),
                "synopsis": chosen.synopsis,
                "text": chapter_text,
            },
            "scenes": scenes,
        }
    )
    return (
        f"Summarize the outline entry '{chosen.title}' (document "
        f"'{chosen.label}', level {chosen.level}).\n\n"
        f"Entry text and child scenes in story order (JSON):\n{data}\n\n"
        "Instructions:\n"
        "- Summarize what happens in it: the action arc, POV characters, "
        "locations, and how it ends.\n"
        "- Note which scenes have synopses and whether the synopses still "
        "match the scene text.\n"
        "- Keep it a few paragraphs; quote at most one short line if it "
        "carries the turn.\n"
        "- If any text says [truncated] or [omitted], part of the text "
        "was cut to fit; summarize what is present and say so."
    )


def _section_prose(project: Project, entry: OutlineEntry) -> str:
    """Prose text of one outline entry's section (no heading/@/% lines)."""
    doc = project.document(entry.handle)
    lines = section_body_lines(doc, entry.section_index)[1:]  # drop heading
    return "\n".join(line for line in lines if not line.startswith(("@", "%")))


def _fit(text: str, budget: int) -> tuple[str, int]:
    """Fit text into ``budget`` chars; return (fitted, chars consumed)."""
    if budget <= 0:
        return "[omitted: output budget exhausted]", 0
    if len(text) > budget:
        return text[:budget] + "\n[truncated]", budget
    return text, len(text)


# --- review_pacing --------------------------------------------------------------------


def review_pacing(config: Config) -> str:
    """Analyze scene lengths and POV rotation."""
    try:
        project = _project(config)
        povs = analysis_domain.pov_distribution(project, include_archive=config.include_archive)
        counts = analysis_domain.word_count_report(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return f"Cannot read the project: {exc}"

    keys = ("level", "title", "chapter", "partition", "own_words", "total_words")
    outline = [{key: row[key] for key in keys} for row in counts["outline"]]
    data = _json(
        {
            "povs": povs["povs"],
            "headings_without_pov": povs["headings_without_pov"],
            "outline": outline,
        }
    )
    return (
        "Review the pacing and POV rotation of this project.\n\n"
        f"Data (JSON): {data}\n\n"
        "Instructions:\n"
        "- POV rotation: how evenly do the POV characters alternate? Long "
        "runs of a single POV or a character who appears once early and "
        "never again are worth flagging. Headings with prose but no own "
        "@pov are listed under headings_without_pov (level tells you whether "
        "they are scenes or chapters).\n"
        "- Scene lengths: use own_words per heading and total_words for "
        "rolled-up chapters. Flag very short scenes (below ~200 words, "
        "unless they are deliberate beats), unusually long scenes, and "
        "chapters whose length varies wildly from their siblings.\n"
        "- Suggest concrete rebalancing moves, phrased as observations for "
        "the author, not edits."
    )


# --- find_plot_threads -------------------------------------------------------------------


def find_plot_threads(config: Config, plot: str) -> str:
    """Follow a ``@plot`` tag through the story."""
    if not plot or not plot.strip():
        return (
            "Provide the plot tag to follow. Use list_tags with the PLOT "
            "category to see defined plot threads."
        )

    try:
        project = _project(config)
        index = build_tag_index(project, include_archive=config.include_archive)
    except NwMcpError as exc:
        return f"Cannot read the project: {exc}"

    key = plot.strip().casefold()
    defs = index.definitions.get(key, [])
    if not defs:
        plot_tags = sorted(
            name
            for name, candidates in index.definitions.items()
            if candidates[0].category == "PLOT"
        )
        if plot_tags:
            return (
                f"No tag '{plot}' is defined in this project. Plot tags that "
                f"exist: {', '.join(plot_tags)}. Re-run with one of them."
            )
        return (
            f"No tag '{plot}' is defined, and this project defines no PLOT "
            "tags at all. Plot threads are tracked with @tag: notes in a "
            "PLOT root and referenced from scenes with @plot:; this project "
            "uses neither."
        )

    try:
        timeline = analysis_domain.character_timeline(
            project, key, include_mentions=True, include_archive=config.include_archive
        )
    except NwMcpError as exc:
        return f"Cannot follow plot '{plot}': {exc}"

    if timeline.get("ambiguous"):
        candidates = _json(timeline["candidates"])
        return (
            f"Plot tag '{plot}' is defined more than once; disambiguate first.\n"
            f"Candidates: {candidates}"
        )

    data = _json(timeline)
    return (
        f"Trace the plot thread '{timeline.get('display_name') or key}' "
        f"(tag '{timeline['tag']}', category {timeline['category']}) through the story.\n\n"
        f"References in story order (JSON):\n{data}\n\n"
        "Instructions:\n"
        "- Follow the thread scene by scene: where it advances (@plot on the "
        "scene), where it only runs in the background (other keywords), and "
        "where it is merely referenced (@mention).\n"
        "- Point out gaps: long stretches of story with no scene carrying "
        "this plot, and whether the synopses suggest the plot stalls or "
        "jumps.\n"
        "- Summarize the arc as it stands: setup, developments, current "
        "state, threads left open.\n"
        "- Read a scene with read_section only when its synopsis is missing "
        "or too thin to judge."
    )
