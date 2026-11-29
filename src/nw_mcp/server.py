"""MCP server wiring and entry point.

Creates the FastMCP instance and registers tools, resources and prompts
phase by phase: read-only core first (Phase 1), analysis (Phase 3), and
opt-in write tools only when ``NW_MCP_ALLOW_WRITE=1`` (Phase 4+). Runs on
stdio: this is a local, single-user tool.
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp import types as mcp_types
from mcp.server.fastmcp import FastMCP

from nw_mcp import __version__
from nw_mcp.config import Config
from nw_mcp.constants import SERVER_NAME
from nw_mcp.mcp_layer import analysis_tools, prompts, read_tools, resources

INSTRUCTIONS = """\
Unofficial MCP server for novelWriter projects.

This server reads and analyzes novelWriter projects (nwProject.nwx and
content/*.md documents) as an analysis and continuity assistant. Writing
is off by default and only available when the user explicitly enables it.

Prefer outlines and synopses over full text, and load full documents only
when needed: they can be large, and keeping context small matters.
"""

logger = logging.getLogger(__name__)


def create_server(config: Config) -> FastMCP:
    """Create the MCP server with tools registered per configuration."""
    mcp = FastMCP(name=SERVER_NAME, instructions=INSTRUCTIONS)

    # --- Read-only core (Phase 1) -------------------------------------------

    @mcp.tool(
        name="get_project_info",
        description=(
            "Report the configured novelWriter project's metadata: title, "
            "author, format version, novel/notes word and character counts, "
            "word-count targets, item counts by type and class, status and "
            "importance labels, and whether novelWriter currently has the "
            "project open (lock file present)."
        ),
        annotations={"readOnlyHint": True},
    )
    def get_project_info() -> dict[str, Any]:
        return read_tools.get_project_info(config)

    @mcp.tool(
        name="list_tree",
        description=(
            "List the project tree (folders, documents and notes) in "
            "project order, with handles, labels, classes, layouts and "
            "status labels. Optionally limit to one root folder (by "
            "handle) or to one item class such as NOVEL, CHARACTER or "
            "WORLD. Use this to find document handles."
        ),
        annotations={"readOnlyHint": True},
    )
    def list_tree(root: str | None = None, item_class: str | None = None) -> dict[str, Any]:
        return read_tools.list_tree(config, root=root, item_class=item_class)

    @mcp.tool(
        name="get_outline",
        description=(
            "Get the novel outline in project order: every partition "
            "(#), chapter (##), scene (###) and section (####) heading "
            "with its synopsis and metadata keywords (@pov, @char, "
            "@location, @plot, ...). Prefer this over reading full "
            "documents to keep context small. Optionally limit to one "
            "novel root (by handle) or one heading level (1-4)."
        ),
        annotations={"readOnlyHint": True},
    )
    def get_outline(root: str | None = None, level: int | None = None) -> dict[str, Any]:
        return read_tools.get_outline(config, root=root, level=level)

    @mcp.tool(
        name="read_document",
        description=(
            "Read the full text of one document, identified by its 13-char "
            "hex handle or exact label. The text is raw: it includes the "
            "document's heading, @keyword and %comment lines. Output is "
            "paginated: use next_offset from the result to continue "
            "reading. Prefer get_outline and read_section when full text "
            "is not needed."
        ),
        annotations={"readOnlyHint": True},
    )
    def read_document(
        handle: str | None = None,
        title: str | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        return read_tools.read_document(config, handle=handle, title=title, offset=offset)

    @mcp.tool(
        name="read_section",
        description=(
            "Read one heading section (chapter, scene or section) of a "
            "document: the heading, its metadata keywords, comments and "
            "prose. Pass 'heading' to pick a section by (sub)title; "
            "omitting it returns the first section. More precise than "
            "reading whole documents."
        ),
        annotations={"readOnlyHint": True},
    )
    def read_section(handle: str, heading: str | None = None) -> dict[str, Any]:
        return read_tools.read_section(config, handle, heading=heading)

    @mcp.tool(
        name="search_text",
        description=(
            "Full-text search across the project's documents (Trash "
            "excluded, Archive included only if enabled). Case-insensitive "
            "substring match by default; set regex=true for regular "
            "expressions. Every document line is searched: prose, "
            "headings, @keyword and %comment metadata lines alike. Returns "
            "short snippets with the document, heading and line number "
            "for each match."
        ),
        annotations={"readOnlyHint": True},
    )
    def search_text(query: str, regex: bool = False, max_results: int = 20) -> dict[str, Any]:
        return read_tools.search_text(config, query, regex=regex, max_results=max_results)

    @mcp.tool(
        name="list_tags",
        description=(
            "List every tag defined in the project, grouped by category "
            "(CHARACTER, WORLD, PLOT, ...), with display names and the "
            "note or document where each tag is defined. Optionally limit "
            "to one category. Use this to discover which characters, "
            "locations and plot threads exist before querying them."
        ),
        annotations={"readOnlyHint": True},
    )
    def list_tags(item_class: str | None = None) -> dict[str, Any]:
        return read_tools.list_tags(config, item_class=item_class)

    @mcp.tool(
        name="get_tag",
        description=(
            "Look up one tag: the note that defines it (with its text) and "
            "every section that references it, in story order, with the "
            "reference keywords (@pov, @char, @location, ...). Tags are "
            "case-insensitive. Mentions (@mention) are excluded unless "
            "include_mentions=true. If the tag name is defined more than "
            "once, returns ambiguous=true with all candidates. For "
            "per-scene roles, locations and synopses use "
            "character_timeline; for multi-tag AND queries use find_scenes."
        ),
        annotations={"readOnlyHint": True},
    )
    def get_tag(tag: str, include_mentions: bool = False) -> dict[str, Any]:
        return read_tools.get_tag(config, tag, include_mentions=include_mentions)

    @mcp.tool(
        name="find_scenes",
        description=(
            "Find outline headings that reference given tags: pass one or "
            "more filters (pov, focus, char, location, plot, time, object, "
            "entity, custom, mention, story); all given filters must match "
            "on the same heading (AND). Matching is case-insensitive and "
            "per heading: a scene inherits nothing from its chapter. "
            "Example: pov='Jane', location='Earth' for 'every scene with "
            "Jane as POV at Earth'. For one tag's defining note and every "
            "reference to it, use get_tag; for per-scene role/location "
            "detail on one tag, use character_timeline."
        ),
        annotations={"readOnlyHint": True},
    )
    def find_scenes(
        pov: str | None = None,
        focus: str | None = None,
        char: str | None = None,
        location: str | None = None,
        plot: str | None = None,
        time: str | None = None,
        object: str | None = None,
        entity: str | None = None,
        custom: str | None = None,
        mention: str | None = None,
        story: str | None = None,
    ) -> dict[str, Any]:
        return read_tools.find_scenes(
            config,
            pov=pov,
            focus=focus,
            char=char,
            location=location,
            plot=plot,
            time=time,
            object=object,
            entity=entity,
            custom=custom,
            mention=mention,
            story=story,
        )

    # --- Analysis (Phase 3) ----------------------------------------------------

    @mcp.tool(
        name="continuity_report",
        description=(
            "Audit the project for continuity gaps: tag references that "
            "point at no defined tag (grouped by keyword), defined tags "
            "nothing references, tags defined more than once, headings "
            "with prose but no @pov of their own, and headings missing a "
            "%Synopsis. Stable grouped output. Run this before editing "
            "or when the user asks what is inconsistent."
        ),
        annotations={"readOnlyHint": True},
    )
    def continuity_report() -> dict[str, Any]:
        return analysis_tools.continuity_report(config)

    @mcp.tool(
        name="character_timeline",
        description=(
            "One character's appearances in story order: heading title "
            "and level, role (@pov/@focus/@char/@mention), @location and "
            "@plot values, synopsis and word count per appearance, plus "
            "a role/location summary. Works for any defined tag; the "
            "most useful for characters. Mentions are included by "
            "default; set include_mentions=false for presence only. For "
            "a tag's defining note and reference sites only, use get_tag."
        ),
        annotations={"readOnlyHint": True},
    )
    def character_timeline(tag: str, include_mentions: bool = True) -> dict[str, Any]:
        return analysis_tools.character_timeline(config, tag, include_mentions=include_mentions)

    @mcp.tool(
        name="pov_distribution",
        description=(
            "POV balance across the novel: per POV character the number "
            "of headings carrying their @pov, total words, chapter "
            "spread and heading levels, in first-appearance order. Also "
            "lists headings with prose but no own @pov. Use for POV "
            "rotation and balance questions."
        ),
        annotations={"readOnlyHint": True},
    )
    def pov_distribution() -> dict[str, Any]:
        return analysis_tools.pov_distribution(config)

    @mcp.tool(
        name="word_count_report",
        description=(
            "Word-count report: computed novel vs notes totals (prose "
            "only) next to the project's recorded numbers, progress "
            "against projectTarget (respecting targetSkipRoots), "
            "per-novel-root and per-status breakdowns, and the outline "
            "with each heading's own words and the roll-up over its "
            "descendants (scenes into chapters into partitions)."
        ),
        annotations={"readOnlyHint": True},
    )
    def word_count_report() -> dict[str, Any]:
        return analysis_tools.word_count_report(config)

    # --- Prompts (Phase 3) -------------------------------------------------------
    # Prebuilt analysis requests; each embeds the data for one task.

    @mcp.prompt(
        name="check_continuity",
        description=(
            "Build a continuity-check request for one character or "
            "location: gathers the tag's defining note and its "
            "appearances in story order (roles, locations, mentions) "
            "and instructs the model to report contradictions."
        ),
    )
    def prompt_check_continuity(tag: str) -> str:
        return prompts.check_continuity(config, tag)

    @mcp.prompt(
        name="summarize_chapter",
        description=(
            "Build a chapter-summary request: the chapter's and scenes' "
            "synopses plus their texts, ready for the model to "
            "summarize. Any outline level matches: an exact heading "
            "title wins over an exact document label, which wins over a "
            "substring match; a document label matches once per "
            "document."
        ),
    )
    def prompt_summarize_chapter(chapter: str) -> str:
        return prompts.summarize_chapter(config, chapter)

    @mcp.prompt(
        name="review_pacing",
        description=(
            "Build a pacing-review request: POV distribution and scene "
            "lengths for rotation and balance analysis."
        ),
    )
    def prompt_review_pacing() -> str:
        return prompts.review_pacing(config)

    @mcp.prompt(
        name="find_plot_threads",
        description=(
            "Build a plot-thread request: follows one @plot tag through "
            "the story in order, with synopses, to trace the arc and "
            "gaps."
        ),
    )
    def prompt_find_plot_threads(plot: str) -> str:
        return prompts.find_plot_threads(config, plot)

    # --- Resources (Phase 2) ---------------------------------------------------
    # Same payloads as the tools, serialized as JSON text. Read-only and
    # bounded exactly like the tools.

    @mcp.resource(
        "novelwriter://project",
        description=(
            "Project metadata: title, author, format version, word counts, "
            "targets, item counts, labels and lock status."
        ),
        mime_type="application/json",
    )
    def resource_project() -> str:
        return resources.project_resource(config)

    @mcp.resource(
        "novelwriter://outline",
        description="The full novel outline with synopses and metadata keywords.",
        mime_type="application/json",
    )
    def resource_outline() -> str:
        return resources.outline_resource(config)

    @mcp.resource(
        "novelwriter://tags",
        description=(
            "The tag index: every defined tag with its definition site, grouped by category."
        ),
        mime_type="application/json",
    )
    def resource_tags() -> str:
        return resources.tags_resource(config)

    @mcp.resource(
        "novelwriter://doc/{handle}",
        description=(
            "One document's full text by 13-char hex handle, paginated "
            "(same payload as read_document)."
        ),
        mime_type="application/json",
    )
    def resource_document(handle: str) -> str:
        return resources.document_resource(config, handle)

    # mcp 1.19.x (pinned <1.20: no win_arm64 wheels for its cryptography
    # dependency) never advertises resource templates: FastMCP's low-level
    # resources/list handler wraps the static resource list without the
    # resourceTemplates field, while template *reads* work fine. Re-register
    # the handler to return both, matching the MCP spec. Drop this shim when
    # the SDK pin is lifted.
    lowlevel = mcp._mcp_server  # no public accessor in this SDK version

    @lowlevel.list_resources()
    async def _list_resources_with_templates() -> mcp_types.ListResourcesResult:
        return mcp_types.ListResourcesResult(
            resources=list(await mcp.list_resources()),
            resourceTemplates=list(await mcp.list_resource_templates()),
        )

    # --- Opt-in write tools (Phase 4+) --------------------------------------
    # Registered only when the user asked for them (plan section 7: write
    # tools must not exist at all unless NW_MCP_ALLOW_WRITE=1).
    if config.allow_write:
        from nw_mcp.mcp_layer import write_tools

        write_tools.register(mcp, config)

    return mcp


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: parse arguments, build the server, run on stdio."""
    parser = argparse.ArgumentParser(
        prog=SERVER_NAME,
        description="Unofficial MCP server for novelWriter projects.",
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=None,
        metavar="PATH",
        help="Path to the novelWriter project folder (overrides NW_PROJECT_PATH).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{SERVER_NAME} {__version__}",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(levelname)s %(name)s: %(message)s",
    )

    config = Config.from_environ()
    if args.project is not None:
        config = replace(config, project_path=args.project)

    mcp = create_server(config)
    logger.info(
        "Starting %s %s (project: %s)",
        SERVER_NAME,
        __version__,
        config.project_path or "not configured",
    )
    mcp.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
