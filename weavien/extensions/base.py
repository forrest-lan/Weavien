from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from weavien.contracts import (
    PresentationBehavior,
    PresentationContext,
    PresentationItem,
    RenderKind,
    StructureNode,
)


@dataclass(frozen=True, slots=True)
class NodePresentationPlugin:
    """Reusable extension helper for one structure type.

    This helper depends only on contracts. It knows neither core registries nor
    interfaces/transports.
    """

    node_type: str
    renderer: str
    behavior: PresentationBehavior = field(default_factory=PresentationBehavior)
    # Presentation flow is independent from StructureKind. A semantic BLOCK
    # must not automatically become a CodeMirror block decoration.
    render_kind: RenderKind = RenderKind.UNIT

    def data_for(self, node: StructureNode) -> dict[str, Any]:
        return {"type": node.type, **dict(node.attrs)}

    def data_for_context(
        self, node: StructureNode, _context: PresentationContext | None
    ) -> dict[str, Any]:
        return self.data_for(node)

    def behavior_for(self, _node: StructureNode) -> PresentationBehavior:
        return self.behavior

    def _present(
        self, node: StructureNode, context: PresentationContext | None
    ) -> PresentationItem:
        if node.type != self.node_type:
            raise ValueError(f"plugin {self.node_type!r} cannot present {node.type!r}")
        return PresentationItem(
            id=node.id,
            kind=self.render_kind,
            source=node.source,
            renderer=self.renderer,
            data=self.data_for_context(node, context),
            behavior=self.behavior_for(node),
        )

    def present(self, node: StructureNode) -> PresentationItem:
        return self._present(node, None)

    def present_with_context(
        self, node: StructureNode, context: PresentationContext
    ) -> PresentationItem:
        return self._present(node, context)
