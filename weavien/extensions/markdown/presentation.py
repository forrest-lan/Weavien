from __future__ import annotations

from copy import deepcopy

from weavien.contracts import (
    IntentScope,
    PresentationBehavior,
    PresentationContext,
    RenderKind,
    RenderMode,
    SourceVisibility,
    StructureNode,
    ResourceResolverPort,
)
from weavien.extensions.base import NodePresentationPlugin

REVEAL_VIEW = PresentationBehavior(
    mode=RenderMode.REPLACE,
    source_visibility=SourceVisibility.ON_INTERACTION,
    atomic=True,
    editable=True,
    intent="source.reveal",
    intent_scope=IntentScope.VIEW,
)
TEMP_VIEW = PresentationBehavior(
    mode=RenderMode.REPLACE,
    source_visibility=SourceVisibility.ON_INTERACTION,
    atomic=True,
    editable=True,
    intent="temp.open",
    intent_scope=IntentScope.VIEW,
)
TASK_TOGGLE = PresentationBehavior(
    mode=RenderMode.REPLACE,
    source_visibility=SourceVisibility.HIDDEN,
    atomic=True,
    editable=True,
    intent="task.toggle",
    intent_scope=IntentScope.DOCUMENT,
)
DECORATE = PresentationBehavior(
    mode=RenderMode.DECORATE,
    source_visibility=SourceVisibility.ALWAYS,
    atomic=False,
    editable=True,
)


class ImagePresentationPlugin(NodePresentationPlugin):
    __slots__ = ("_resource_resolver",)

    def __init__(self, resource_resolver: ResourceResolverPort | None = None) -> None:
        super().__init__(
            "image",
            "image",
            REVEAL_VIEW,
        )
        object.__setattr__(self, "_resource_resolver", resource_resolver)

    def data_for(self, node: StructureNode) -> dict[str, str]:
        data = {"src": str(node.attrs.get("src") or ""), "alt": str(node.attrs.get("alt") or "")}
        title = str(node.attrs.get("title") or "")
        if title:
            data["title"] = title
        return data

    def data_for_context(
        self, node: StructureNode, context: PresentationContext | None
    ) -> dict[str, str]:
        data = self.data_for(node)
        if self._resource_resolver is None:
            return data
        resolution = self._resource_resolver.resolve(
            data["src"],
            document_path=(context.path if context is not None else None),
        )
        if resolution.uri:
            data["resolvedSrc"] = resolution.uri
        return data




class ThematicBreakPresentationPlugin(NodePresentationPlugin):
    def __init__(self) -> None:
        super().__init__(
            "thematic_break",
            "thematic-break",
            REVEAL_VIEW,
        )

class InlineMathPresentationPlugin(NodePresentationPlugin):
    def __init__(self) -> None:
        super().__init__(
            "math_inline",
            "math",
            REVEAL_VIEW,
        )

    def data_for(self, node: StructureNode) -> dict[str, object]:
        return {"tex": str(node.attrs.get("tex") or ""), "display": False}


class BlockMathPresentationPlugin(NodePresentationPlugin):
    def __init__(self) -> None:
        super().__init__(
            "math_block",
            "math",
            REVEAL_VIEW,
        )

    def data_for(self, node: StructureNode) -> dict[str, object]:
        return {"tex": str(node.attrs.get("tex") or ""), "display": True}


class MermaidPresentationPlugin(NodePresentationPlugin):
    """EN: Mermaid uses a transient, source-revealable view.
    中：Mermaid 仅是可回源的临时视图，语义仍归 Structure。
    """

    def __init__(self) -> None:
        super().__init__(
            "mermaid", "mermaid",
            REVEAL_VIEW,
            # A multiline SVG view needs a genuine block widget. This is an
            # explicit rendering choice, NOT derived from StructureKind.BLOCK.
            render_kind=RenderKind.BLOCK,
        )

    def behavior_for(self, node: StructureNode) -> PresentationBehavior:
        if str(node.attrs.get("code") or "").strip():
            return self.behavior
        return PresentationBehavior(
            mode=RenderMode.DECORATE,
            source_visibility=SourceVisibility.ALWAYS,
            atomic=False,
            editable=True,
        )


class MindmapPresentationPlugin(NodePresentationPlugin):
    def __init__(self) -> None:
        super().__init__(
            "mindmap",
            "mindmap",
            TEMP_VIEW,
            render_kind=RenderKind.BLOCK,
        )
    def behavior_for(self, node: StructureNode) -> PresentationBehavior:
        # Empty/invalid mindmaps have no semantic nodes to edit visually. The
        # generic source reveal remains the safe recovery path.
        if int(node.attrs.get("count") or 0) > 0:
            return self.behavior
        return PresentationBehavior(
            mode=RenderMode.REPLACE,
            source_visibility=SourceVisibility.ON_INTERACTION,
            atomic=True,
            editable=True,
            intent="source.reveal",
            intent_scope=IntentScope.VIEW,
        )

    def data_for(self, node: StructureNode) -> dict[str, object]:
        return {
            "tree": deepcopy(node.attrs.get("root")),
            "count": int(node.attrs.get("count") or 0),
            "warnings": list(node.attrs.get("warnings") or []),
        }


class TablePresentationPlugin(NodePresentationPlugin):
    def __init__(self) -> None:
        super().__init__(
            "table",
            "table",
            TEMP_VIEW,
            render_kind=RenderKind.BLOCK,
        )

    def data_for(self, node: StructureNode) -> dict[str, object]:
        return {
            "headers": list(node.attrs.get("headers") or []),
            "rows": [list(row) for row in (node.attrs.get("rows") or [])],
            "alignments": list(node.attrs.get("alignments") or []),
            "headerInlines": deepcopy(node.attrs.get("headerInlines") or []),
            "rowInlines": deepcopy(node.attrs.get("rowInlines") or []),
        }


class TaskCheckboxPresentationPlugin(NodePresentationPlugin):
    def __init__(self) -> None:
        super().__init__(
            "task_checkbox",
            "task-checkbox",
            TASK_TOGGLE,
        )

    def data_for(self, node: StructureNode) -> dict[str, bool]:
        return {"checked": bool(node.attrs.get("checked"))}


def markdown_presentation_plugins(resource_resolver: ResourceResolverPort | None = None) -> tuple[NodePresentationPlugin, ...]:
    return (
        NodePresentationPlugin("heading", "heading", DECORATE),
        NodePresentationPlugin("paragraph", "paragraph", DECORATE),
        NodePresentationPlugin("list_item", "list-item", DECORATE),
        NodePresentationPlugin("blockquote", "blockquote", DECORATE),
        NodePresentationPlugin("callout", "callout", DECORATE),
        ThematicBreakPresentationPlugin(),
        NodePresentationPlugin("code_block", "code-block", DECORATE),
        MermaidPresentationPlugin(),
        NodePresentationPlugin("strong", "strong", DECORATE),
        NodePresentationPlugin("emphasis", "emphasis", DECORATE),
        NodePresentationPlugin("strikethrough", "strikethrough", DECORATE),
        NodePresentationPlugin("link", "link", DECORATE),
        NodePresentationPlugin("autolink", "autolink", DECORATE),
        NodePresentationPlugin("link_definition", "link-definition", DECORATE),
        NodePresentationPlugin("footnote_definition", "footnote-definition", DECORATE),
        NodePresentationPlugin("footnote_reference", "footnote-reference", DECORATE),
        NodePresentationPlugin("code_inline", "code-inline", DECORATE),
        ImagePresentationPlugin(resource_resolver),
        InlineMathPresentationPlugin(),
        BlockMathPresentationPlugin(),
        MindmapPresentationPlugin(),
        TablePresentationPlugin(),
        TaskCheckboxPresentationPlugin(),
    )
