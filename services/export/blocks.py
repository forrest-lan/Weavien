"""Preview-format block model for exports.

An export must reproduce the *rendered document*, i.e. exactly the content model
the on-screen preview already uses.  Re-scanning Markdown lines here with ad-hoc
regular expressions would duplicate (and inevitably drift from) the semantics the
Markdown Extension owns, so this module instead consumes the Extension directly:

1. ``MarkdownStructureParser.parse(snapshot)`` produces Structure.
2. Each node is projected through the registered presentation plugins, which is
   the same step the live preview performs.
3. Presentation items are *flat* (a block and its inline children are separate
   items), so inline items are re-nested into their enclosing block by source
   range.

The result is a small plain-Python model (``Block`` / ``InlineRun``) with no
weavien/core/interfaces, editor, DOM or filesystem coupling — the HTML and DOCX
writers only need this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from weavien.contracts import (
    DocumentSnapshot,
    PresentationContext,
    StructureKind,
    TextRange,
)
from weavien.extensions.markdown.parser import MarkdownStructureParser
from weavien.extensions.markdown.presentation import markdown_presentation_plugins

from .highlight import Token, highlight

# --------------------------------------------------------------------------- model


@dataclass(slots=True)
class InlineRun:
    """One inline span of a block.

    ``kind`` distinguishes plain text from the units a feature renderer needs
    (``image``, ``math``, ``footnote``).  Formatting flags are additive so a
    single run can be simultaneously bold, italic and a link.
    """

    text: str = ""
    kind: str = "text"
    bold: bool = False
    italic: bool = False
    strike: bool = False
    code: bool = False
    math: bool = False
    link_href: str = ""
    image_src: str = ""
    image_alt: str = ""
    label: str = ""


@dataclass(slots=True)
class Block:
    """One ordered, nestable document block in preview format."""

    kind: str
    level: int = 0
    text: str = ""
    runs: tuple[InlineRun, ...] = ()
    marker: str = ""
    ordered: bool = False
    indent: int = 0
    checked: bool | None = None
    language: str = ""
    code_lines: tuple[tuple[Token, ...], ...] = ()
    headers: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    alignments: tuple[str, ...] = ()
    tree: dict | None = None
    tex: str = ""
    display_math: bool = False
    src: str = ""
    alt: str = ""
    href: str = ""
    label: str = ""
    variant: str = ""
    title: str = ""
    children: tuple["Block", ...] = ()
    source_from: int = 0
    source_to: int = 0
    data: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ helpers

    def plain_text(self) -> str:
        if self.kind in ("code-block", "mermaid"):
            return "\n".join("".join(token.text for token in line) for line in self.code_lines)
        if self.runs:
            return "".join(run.text for run in self.runs)
        return self.text


# ------------------------------------------------------------------- entry point


def build_blocks(
    text: str,
    document_id: str = "export",
    revision: int = 1,
    path: str | None = None,
) -> list[Block]:
    """Project Markdown source into the preview-format block model.

    Never raises: a node the exporter does not understand (or that fails to
    present) degrades to its own source text.
    """

    source = str(text if text is not None else "")
    snapshot = DocumentSnapshot(
        document_id=str(document_id or "export"),
        text=source,
        revision=int(revision),
        saved_revision=int(revision),
        path=path,
    )

    try:
        document = MarkdownStructureParser().parse(snapshot)
    except Exception:  # noqa: BLE001 - export must never fail on hostile input
        return [_fallback_block(source, 0, len(source))]

    registry = _plugin_registry()
    context = PresentationContext.from_snapshot(snapshot)

    # One flat projection, exactly like the live preview build.
    projections: list[tuple[object, object]] = []
    for node in document.walk():
        item = _present(registry, node, context)
        if item is not None:
            projections.append((node, item))

    inline_items = [
        (node, item)
        for node, item in projections
        if getattr(node, "kind", None) == StructureKind.UNIT
    ]

    blocks: list[Block] = []
    for node in document.nodes:
        try:
            item = _present(registry, node, context)
            if item is None:
                blocks.append(_fallback_block(source, node.source.start, node.source.end))
                continue
            nested = [
                (inline_node, inline_item)
                for inline_node, inline_item in inline_items
                if inline_node is not node and _contains(node.source, inline_item.source)
            ]
            blocks.append(_build_block(item, nested, source))
        except Exception:  # noqa: BLE001
            blocks.append(_fallback_block(source, node.source.start, node.source.end))

    return _nest_list_items(blocks)


# --------------------------------------------------------------------- projection


def _plugin_registry() -> dict[str, object]:
    registry: dict[str, object] = {}
    for plugin in markdown_presentation_plugins(None):
        registry[str(plugin.node_type)] = plugin
    return registry


def _present(registry: dict[str, object], node, context: PresentationContext):
    plugin = registry.get(str(getattr(node, "type", "")))
    if plugin is None:
        return None
    presenter = getattr(plugin, "present_with_context", None)
    if callable(presenter):
        try:
            return presenter(node, context)
        except Exception:  # noqa: BLE001
            pass
    return plugin.present(node)  # type: ignore[attr-defined]


def _contains(outer: TextRange, inner: TextRange) -> bool:
    return inner.start >= outer.start and inner.end <= outer.end


def _slice(text: str, value) -> str:
    try:
        start = int(value.get("from", 0))
        end = int(value.get("to", 0))
    except Exception:  # noqa: BLE001
        return ""
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    return text[start:end]


def _range_of(item) -> TextRange:
    source = getattr(item, "source", None)
    if isinstance(source, TextRange):
        return source
    return TextRange(0, 0)


def _fallback_block(text: str, start: int, end: int) -> Block:
    start = max(0, min(int(start), len(text)))
    end = max(start, min(int(end), len(text)))
    body = text[start:end]
    return Block(
        kind="paragraph",
        text=body,
        runs=(InlineRun(text=body),) if body else (),
        source_from=start,
        source_to=end,
    )


# ------------------------------------------------------------------ block build


def _build_block(item, nested, text: str) -> Block:
    renderer = str(getattr(item, "renderer", "") or "")
    data = dict(getattr(item, "data", {}) or {})
    path = _builders.get(renderer)
    if path is None:
        return _plain_block(text, _range_of(item), renderer=renderer)
    return path(item, data, nested, text)


def _plain_block(text: str, source: TextRange, *, renderer: str = "") -> Block:
    body = _slice(text, {"from": source.start, "to": source.end})
    return Block(
        kind="paragraph",
        text=body,
        runs=(InlineRun(text=body),) if body else (),
        source_from=source.start,
        source_to=source.end,
        data={"renderer": renderer},
    )


def _inline_pairs(nested) -> list[tuple[str, TextRange, dict]]:
    out: list[tuple[str, TextRange, dict]] = []
    for _node, item in nested:
        out.append((str(getattr(item, "renderer", "") or ""), _range_of(item), dict(getattr(item, "data", {}) or {})))
    out.sort(key=lambda value: (value[1].start, value[1].end))
    return out


def _build_runs(text: str, start: int, end: int, inline: list[tuple[str, TextRange, dict]]) -> tuple[InlineRun, ...]:
    """Rebuild inline runs for the block content range ``[start, end)``."""

    runs: list[InlineRun] = []
    cursor = start
    for renderer, source, data in inline:
        if source.end <= start or source.start >= end:
            continue
        if source.start < cursor:
            continue
        if source.start > cursor:
            runs.append(InlineRun(text=text[cursor:source.start]))
        runs.extend(_inline_runs(renderer, text, source, data))
        cursor = source.end
    if cursor < end:
        runs.append(InlineRun(text=text[cursor:end]))
    return tuple(run for run in runs if run.text or run.kind != "text")


def _inline_runs(renderer: str, text: str, source: TextRange, data: dict) -> list[InlineRun]:
    start, end = source.start, source.end
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    raw = text[start:end]

    if renderer == "strong":
        marker = str(data.get("marker") or "**")
        return [InlineRun(text=_strip_marker(raw, marker), bold=True)]
    if renderer == "emphasis":
        marker = str(data.get("marker") or "*")
        return [InlineRun(text=_strip_marker(raw, marker), italic=True)]
    if renderer == "strikethrough":
        return [InlineRun(text=_strip_marker(raw, str(data.get("marker") or "~~")), strike=True)]
    if renderer == "code-inline":
        marker = str(data.get("marker") or "`")
        return [InlineRun(text=_strip_marker(raw, marker), code=True)]
    if renderer == "link":
        label = str(data.get("label") or "")
        if not label and data.get("labelRange"):
            label = _slice(text, data["labelRange"])
        return [InlineRun(text=label or raw, link_href=str(data.get("href") or ""))]
    if renderer == "autolink":
        label = str(data.get("label") or "")
        return [InlineRun(text=label or raw, link_href=str(data.get("href") or ""))]
    if renderer == "image":
        src = str(data.get("src") or data.get("resolvedSrc") or "")
        alt = str(data.get("alt") or "")
        return [InlineRun(text=alt, kind="image", image_src=src, image_alt=alt)]
    if renderer == "math":
        return [InlineRun(text=str(data.get("tex") or ""), kind="math", math=True)]
    if renderer == "footnote-reference":
        label = str(data.get("label") or "")
        return [InlineRun(text=label, kind="footnote", label=label)]
    if renderer == "task-checkbox":
        return []
    # Unknown inline unit: keep its source text verbatim rather than dropping it.
    return [InlineRun(text=raw)]


def _strip_marker(raw: str, marker: str) -> str:
    length = len(marker)
    if length and len(raw) >= 2 * length and raw.startswith(marker) and raw.endswith(marker):
        return raw[length:-length]
    return raw


# --------------------------------------------------------------- block builders


def _heading(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    content = data.get("contentRange") or {"from": source.start, "to": source.end}
    start = int(content.get("from", source.start))
    end = int(content.get("to", source.end))
    body = _slice(text, content)
    return Block(
        kind="heading",
        level=max(1, min(6, int(data.get("level") or 1))),
        text=body,
        runs=_build_runs(text, start, end, _inline_pairs(nested)),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _paragraph(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    runs = _build_runs(text, source.start, source.end, _inline_pairs(nested))
    body = _slice(text, {"from": source.start, "to": source.end})

    # A paragraph whose entire content is one image is a document-level image.
    visible = [run for run in runs if run.kind != "text" or run.text.strip()]
    if len(visible) == 1 and visible[0].kind == "image":
        run = visible[0]
        return Block(
            kind="image",
            text=run.image_alt,
            runs=runs,
            src=run.image_src,
            alt=run.image_alt,
            source_from=source.start,
            source_to=source.end,
            data=data,
        )

    return Block(
        kind="paragraph",
        text=body,
        runs=runs,
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _list_item(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    content = data.get("contentRange") or {"from": source.start, "to": source.end}
    start = int(content.get("from", source.start))
    end = int(content.get("to", source.end))
    task = bool(data.get("task"))
    checked = bool(data.get("checked")) if task else None
    marker = str(data.get("marker") or "-")
    if task:
        start += len("[x]")
        start = min(start, end)
    pairs = [pair for pair in _inline_pairs(nested) if pair[0] != "task-checkbox"]
    runs = _build_runs(text, start, end, pairs)
    if task and runs and runs[0].kind == "text":
        # The parser's task marker consumes its trailing space; drop it so the
        # rendered checkbox and label do not double-space.
        runs = (InlineRun(text=runs[0].text.lstrip()),) + tuple(runs[1:])
    return Block(
        kind="list-item",
        text=_slice(text, {"from": start, "to": end}),
        runs=runs,
        marker=marker,
        ordered=marker[:1].isdigit(),
        indent=max(0, int(data.get("indentColumns") or 0)),
        checked=checked,
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _blockquote(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    content = data.get("contentRange") or {"from": source.start, "to": source.end}
    start = int(content.get("from", source.start))
    end = int(content.get("to", source.end))
    return Block(
        kind="blockquote",
        text=_slice(text, content),
        runs=_build_runs(text, start, end, _inline_pairs(nested)),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _callout(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    body = str(data.get("body") or "")
    return Block(
        kind="callout",
        variant=str(data.get("variant") or "NOTE").upper(),
        title=str(data.get("title") or ""),
        text=body,
        runs=(InlineRun(text=body),) if body else (),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _thematic_break(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    return Block(kind="thematic-break", source_from=source.start, source_to=source.end, data=data)


def _code_block(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    content = data.get("contentRange") or {"from": source.start, "to": source.end}
    code = _slice(text, content)
    language = str(data.get("language") or "")
    return Block(
        kind="code-block",
        language=language,
        text=code,
        code_lines=highlight(code, language),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _mermaid(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    code = str(data.get("code") or "")
    return Block(
        kind="mermaid",
        language=str(data.get("language") or "mermaid"),
        text=code,
        code_lines=highlight(code, "mermaid"),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _table(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    return Block(
        kind="table",
        headers=tuple(str(value) for value in (data.get("headers") or [])),
        rows=tuple(tuple(str(cell) for cell in row) for row in (data.get("rows") or [])),
        alignments=tuple(str(value) for value in (data.get("alignments") or [])),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _mindmap(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    tree = data.get("tree")
    return Block(
        kind="mindmap",
        tree=tree if isinstance(tree, dict) else None,
        text="",
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _math_block(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    return Block(
        kind="math",
        tex=str(data.get("tex") or ""),
        display_math=bool(data.get("display", True)),
        text=str(data.get("tex") or ""),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _image_block(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    alt = str(data.get("alt") or "")
    return Block(
        kind="image",
        src=str(data.get("src") or data.get("resolvedSrc") or ""),
        alt=alt,
        text=alt,
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _link_definition(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    return Block(
        kind="link-definition",
        label=str(data.get("label") or ""),
        href=str(data.get("href") or ""),
        title=str(data.get("title") or ""),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


def _footnote_definition(item, data: dict, nested, text: str) -> Block:
    source = _range_of(item)
    content = data.get("contentRange") or {"from": source.start, "to": source.end}
    start = int(content.get("from", source.start))
    end = int(content.get("to", source.end))
    return Block(
        kind="footnote-definition",
        label=str(data.get("label") or ""),
        text=_slice(text, content),
        runs=_build_runs(text, start, end, _inline_pairs(nested)),
        source_from=source.start,
        source_to=source.end,
        data=data,
    )


_builders = {
    "heading": _heading,
    "paragraph": _paragraph,
    "list-item": _list_item,
    "blockquote": _blockquote,
    "callout": _callout,
    "thematic-break": _thematic_break,
    "code-block": _code_block,
    "mermaid": _mermaid,
    "table": _table,
    "mindmap": _mindmap,
    "math": _math_block,
    "image": _image_block,
    "link-definition": _link_definition,
    "footnote-definition": _footnote_definition,
}


# ------------------------------------------------------------------- list nesting


def _nest_list_items(blocks: list[Block]) -> list[Block]:
    """Nest list items by indentation, preserving document order."""

    out: list[Block] = []
    stack: list[tuple[int, Block]] = []
    for block in blocks:
        if block.kind != "list-item":
            stack = []
            out.append(block)
            continue
        while stack and block.indent <= stack[-1][0]:
            stack.pop()
        if stack:
            parent = stack[-1][1]
            parent.children = parent.children + (block,)
        else:
            out.append(block)
        stack.append((block.indent, block))
    return out


__all__ = ["Block", "InlineRun", "build_blocks"]
