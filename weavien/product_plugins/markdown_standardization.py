"""Reusable Markdown standardization plugin for RAG, Agents and AI extensions."""
from __future__ import annotations

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin
from services.markdown_standardization import MarkdownStandardizationService


def build_markdown_standardization_plugin(service: MarkdownStandardizationService | None = None) -> Plugin:
    standardizer = service or MarkdownStandardizationService()

    def activate(context):
        context.register_service("markdown.standardizer", standardizer)

        def standardize(content, source_format="markdown"):
            return standardizer.normalize(content, source_format).to_dict()

        context.register_command("markdown.standardize", standardize)

    return Plugin(PluginManifest(
        id="weavien.markdown-standardization",
        version="0.1.0",
        name="Markdown 转换与标准化",
        type=PluginType.SERVICE,
        contributes=PluginContributions(
            commands=("markdown.standardize",),
            services=("markdown.standardizer",),
        ),
        permissions=("command.register", "service.register"),
    ), activate)
