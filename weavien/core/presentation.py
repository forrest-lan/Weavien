from __future__ import annotations

from collections.abc import Iterable

from weavien.contracts import (
    ContextualPresentationPluginPort,
    DocumentSnapshot,
    PresentationContext,
    PresentationItem,
    PresentationPluginPort,
    PresentationPort,
    PresentationUpdate,
    StructureNode,
    StructureParserPort,
)


class PresentationPluginRegistry:
    """Core registry for presentation contracts.

    The registry knows only contract objects. It does not know Markdown,
    CodeMirror, DOM, HTTP, pywebview, or any concrete extension package.
    """

    def __init__(self, plugins: Iterable[PresentationPluginPort] = ()) -> None:
        self._plugins: dict[str, PresentationPluginPort] = {}
        for plugin in plugins:
            self.register(plugin)

    def register(self, plugin: PresentationPluginPort, *, replace: bool = False) -> None:
        node_type = str(plugin.node_type)
        if not node_type:
            raise ValueError("presentation plugin node_type is required")
        if node_type in self._plugins and not replace:
            raise ValueError(f"presentation plugin already registered: {node_type}")
        self._plugins[node_type] = plugin

    def unregister(self, node_type: str) -> PresentationPluginPort | None:
        return self._plugins.pop(str(node_type), None)

    def plugin_for_type(self, node_type: str) -> PresentationPluginPort | None:
        return self._plugins.get(str(node_type))

    def plugin_for(self, node: StructureNode) -> PresentationPluginPort | None:
        return self.plugin_for_type(node.type)

    def present(
        self, node: StructureNode, context: PresentationContext | None = None
    ) -> PresentationItem | None:
        plugin = self.plugin_for(node)
        if plugin is None:
            return None
        if context is not None and isinstance(plugin, ContextualPresentationPluginPort):
            return plugin.present_with_context(node, context)
        return plugin.present(node)

    def node_types(self) -> tuple[str, ...]:
        return tuple(self._plugins)


class PresentationService(PresentationPort):
    """Project structured text through registered presentation contracts."""

    def __init__(self, parser: StructureParserPort, plugins: PresentationPluginRegistry) -> None:
        self.parser = parser
        self.plugins = plugins

    def build(self, snapshot: DocumentSnapshot) -> PresentationUpdate:
        document = self.parser.parse(snapshot)
        context = PresentationContext.from_snapshot(snapshot)
        items = tuple(
            item
            for node in document.walk()
            if (item := self.plugins.present(node, context)) is not None
        )
        return PresentationUpdate(snapshot.document_id, snapshot.revision, items)
