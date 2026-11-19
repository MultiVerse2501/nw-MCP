"""Tag index (Phase 2) -- the story bible.

Collects every defined tag (``@tag:``) and every tag reference
(``@pov``, ``@char``, ``@location``, ...) from all parsed documents --
novel documents *and* notes, since definitions live in notes and (since
novelWriter 2.6) on novel documents too.

Semantics follow the published docs and black-box observation of
novelWriter's own index cache (see staged-plan/source-of-truth-map.md):

- Tags are case-insensitive (novelWriter >= 2.2); the canonical key is the
  lowercased tag name, the authored spelling and ``|`` display name are
  preserved.
- A tag's category is the class of the root folder its defining document
  lives in (CHARACTER, WORLD, PLOT, TIMELINE, OBJECT, ENTITY, CUSTOM,
  NOVEL).
- **References are not inherited.** A heading section references tags
  through its own keyword lines only; a chapter's ``@pov`` does not apply
  to its scenes. Matching is per heading section, literal.
- ``@mention`` records "mentioned but not present" and stays distinct
  from presence keywords such as ``@char`` in the reference's keyword list.
- ``@story`` references tags defined on novel documents.
- Tags are unique project-wide; a name defined twice is recorded (both
  definitions kept) and reported by :func:`get_tag` as ambiguous.
  Undefined references are recorded, not errors (Phase 3 continuity fuel).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from nw_mcp.errors import TagNotFoundError
from nw_mcp.storage.documents import Heading
from nw_mcp.storage.project import Project

#: Keywords that reference tags (novelWriter docs: tags_and_references.rst).
REFERENCE_KEYWORDS: tuple[str, ...] = (
    "pov",
    "focus",
    "char",
    "location",
    "plot",
    "time",
    "object",
    "entity",
    "custom",
    "mention",
    "story",
)


@dataclass(frozen=True, slots=True)
class TagDefinition:
    """One ``@tag:`` declaration: a tag name bound to a heading section."""

    tag: str  # canonical lowercased
    name: str  # as authored
    display_name: str  # after '|'; defaults to the name
    category: str  # class of the root folder (CHARACTER, WORLD, NOVEL, ...)
    handle: str  # defining document
    label: str  # defining document label (tree name)
    root_label: str
    heading_index: int  # section index within the document
    heading: Heading | None  # None for pre-heading content


@dataclass(frozen=True, slots=True)
class TagReference:
    """One heading section referencing a defined tag (keywords grouped)."""

    tag: str  # canonical lowercased
    keywords: tuple[str, ...]  # e.g. ("pov", "char") -- first-seen order
    handle: str  # referencing document
    label: str
    root_label: str
    heading_index: int
    heading: Heading | None


@dataclass(frozen=True, slots=True)
class UndefinedReference:
    """A keyword value that does not match any defined tag."""

    tag: str
    keyword: str  # which reference keyword carried it
    handle: str
    label: str
    heading_index: int
    heading: Heading | None


@dataclass(frozen=True, slots=True)
class TagIndex:
    """The story bible: definitions (by canonical tag), references, gaps."""

    definitions: dict[str, list[TagDefinition]]  # >1 entry = duplicate tag
    references: tuple[TagReference, ...]  # project order
    undefined: tuple[UndefinedReference, ...]  # project order


@dataclass(frozen=True, slots=True)
class TagLookup:
    """Result of :func:`get_tag`.

    ``ambiguous`` is True when the tag name is defined more than once;
    ``candidates`` then carries every definition and ``references`` is
    empty (the caller must disambiguate first).
    """

    tag: str
    ambiguous: bool
    definition: TagDefinition | None
    candidates: tuple[TagDefinition, ...] = ()
    references: tuple[TagReference, ...] = ()


def build_tag_index(project: Project, *, include_archive: bool = False) -> TagIndex:
    """Index every tag definition and reference in the project.

    Walks all FILE documents in physical order (novel documents and notes
    alike -- both can define and reference tags). Trash is never included;
    Archive roots only when ``include_archive`` is set, mirroring the
    outline/search policy. TEMPLATE documents are excluded: novelWriter's
    own tag index does not index them (verified against the sample
    project, whose templates carry a literal ``@tag: Name`` placeholder).
    """
    roots = [
        item
        for item in project.items()
        if item.item_type == "ROOT"
        and item.item_class not in ("TRASH", "TEMPLATE")
        and (item.item_class != "ARCHIVE" or include_archive)
    ]

    scanned: list[tuple[str, str, str, str, list]] = []
    for root in roots:
        for item in _walk(project, root.handle):
            if item.item_type != "FILE":
                continue  # layout does not matter: notes and novel docs both count
            doc = project.document(item.handle)
            scanned.append((item.handle, item.name, root.name, root.item_class, doc.sections))

    # Pass 1: definitions. A reference may point at a tag defined later in
    # scan order, so every definition is collected before any reference.
    definitions: dict[str, list[TagDefinition]] = {}
    for handle, label, root_label, root_class, sections in scanned:
        for index, section in enumerate(sections):
            for value in section.keywords.get("tag", ()):
                name, display = _split_tag(value)
                definitions.setdefault(name.casefold(), []).append(
                    TagDefinition(
                        tag=name.casefold(),
                        name=name,
                        display_name=display,
                        category=root_class,
                        handle=handle,
                        label=label,
                        root_label=root_label,
                        heading_index=index,
                        heading=section.heading,
                    )
                )

    # Pass 2: references, grouped per (document, heading, tag) so that one
    # tag referenced by several keywords on one heading yields one entry.
    grouped: dict[tuple[str, int, str], list[str]] = {}
    where: dict[tuple[str, int, str], tuple[str, str, Heading | None]] = {}
    undefined: list[UndefinedReference] = []
    for handle, label, root_label, _root_class, sections in scanned:
        for index, section in enumerate(sections):
            for keyword in REFERENCE_KEYWORDS:
                for value in section.keywords.get(keyword, ()):
                    key = (handle, index, value.casefold())
                    if value.casefold() not in definitions:
                        undefined.append(
                            UndefinedReference(
                                tag=value,
                                keyword=keyword,
                                handle=handle,
                                label=label,
                                heading_index=index,
                                heading=section.heading,
                            )
                        )
                        continue
                    if key not in grouped:
                        grouped[key] = []
                        where[key] = (label, root_label, section.heading)
                    if keyword not in grouped[key]:
                        grouped[key].append(keyword)

    references = tuple(
        TagReference(
            tag=key[2],
            keywords=tuple(keywords),
            handle=key[0],
            label=where[key][0],
            root_label=where[key][1],
            heading_index=key[1],
            heading=where[key][2],
        )
        for key, keywords in grouped.items()
    )
    return TagIndex(
        definitions=definitions,
        references=references,
        undefined=tuple(undefined),
    )


def get_tag(
    project: Project, tag: str, *, include_mentions: bool = False, include_archive: bool = False
) -> TagLookup:
    """Look up one tag: its definition and every reference to it.

    Raises :class:`~nw_mcp.errors.TagNotFoundError` when the tag is not
    defined. With ``include_mentions=False`` (default), references whose
    keywords are all ``mention`` are left out -- a mention is "talked
    about", not "present".
    """
    index = build_tag_index(project, include_archive=include_archive)
    key = tag.strip().casefold()
    defs = index.definitions.get(key, [])
    if not defs:
        raise TagNotFoundError(tag)
    if len(defs) > 1:
        return TagLookup(tag=key, ambiguous=True, definition=None, candidates=tuple(defs))

    refs = [ref for ref in index.references if ref.tag == key]
    if not include_mentions:
        refs = [ref for ref in refs if any(keyword != "mention" for keyword in ref.keywords)]
    return TagLookup(tag=key, ambiguous=False, definition=defs[0], references=tuple(refs))


def find_scenes(
    project: Project, filters: Mapping[str, str], *, include_archive: bool = False
) -> list:
    """Return outline entries whose own keywords match every filter (AND).

    Filters map a reference keyword (``pov``, ``char``, ``location``, ...)
    to a tag name; values compare case-insensitively against the section's
    literal keyword values. Entries at any outline level can match, since
    chapters and partitions may carry references on their own text; the
    caller can filter the result on ``level``. Matching inherits nothing:
    a scene without its own ``@pov`` line does not match its chapter's POV.

    No filters (or only blank values) returns the full outline.
    """
    from nw_mcp.domain.outline import build_outline  # local import: outline imports documents only

    wanted = {
        key: value.strip().casefold()
        for key, value in filters.items()
        if value is not None and value.strip()
    }
    if not wanted:
        return build_outline(project, include_archive=include_archive)

    entries = build_outline(project, include_archive=include_archive)
    return [
        entry
        for entry in entries
        if all(
            any(value.casefold() == needle for value in entry.keywords.get(key, ()))
            for key, needle in wanted.items()
        )
    ]


def _walk(project: Project, handle: str):
    """Yield descendants of ``handle`` depth-first, in physical order."""
    for child in project.children(handle):
        yield child
        yield from _walk(project, child.handle)


def _split_tag(value: str) -> tuple[str, str]:
    """Split ``Name | Display Name`` into (name, display_name)."""
    name, _, display = value.partition("|")
    name = name.strip()
    display = display.strip() or name
    return name, display
