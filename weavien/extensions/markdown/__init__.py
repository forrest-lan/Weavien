from __future__ import annotations

from weavien.contracts import PluginCapability, PluginManifest, ResourceResolverPort
from weavien.core.plugin_runtime import Plugin
from .interaction import MindmapApplyHandler, TableApplyHandler, TaskToggleHandler, markdown_interaction_handlers
from .parser import MarkdownStructureParser
from .presentation import markdown_presentation_plugins
from .table import MarkdownTableParser, ParsedTable, TableData


def build_markdown_plugin(resource_resolver: ResourceResolverPort | None = None) -> Plugin:
    return Plugin(
        manifest=PluginManifest(
            id="weavien.markdown",
            version="0.16.0",
            name="Weavien Markdown",
            capabilities=(
                PluginCapability.STRUCTURE,
                PluginCapability.PRESENTATION,
                PluginCapability.INTERACTION,
                PluginCapability.RENDERER,
            ),
        ),
        activate=lambda _context: None,
        format_parsers=(("markdown", MarkdownStructureParser()),),
        presentation_plugins=markdown_presentation_plugins(resource_resolver),
        interaction_handlers=markdown_interaction_handlers(),
    )

__all__ = [name for name in globals() if not name.startswith("_")]
