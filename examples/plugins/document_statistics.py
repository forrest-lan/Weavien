"""Minimal read-only Weavien product plugin, API v1.

This is an instructional example, not a replacement for the editor's live
status-bar metrics. It only reads a confirmed Source snapshot and registers
one command; it cannot edit a document or access CodeMirror.
"""

from __future__ import annotations

from services.document_metrics import calculate_statistics

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin

PLUGIN_ID = "example.document-statistics"
COMMAND_ID = "example.document-statistics.show"



def create_plugin() -> Plugin:
    def activate(context):
        def get_statistics(document_id: str) -> dict:
            document = context.documents.read_document(str(document_id))
            source = document.source.text
            # This simple example counts raw Source, including Markdown markers.
            # A production statistics feature may use Structure to exclude syntax.
            return {
                "documentId": document.id,
                "revision": document.revision,
                **calculate_statistics(source),
                "title": document.title or document.filename or "未命名文档",
            }

        context.register_command(COMMAND_ID, get_statistics)

    return Plugin(
        manifest=PluginManifest(
            id=PLUGIN_ID,
            version="1.0.0",
            name="文档统计（插件示例）",
            type=PluginType.COMMAND,
            contributes=PluginContributions(commands=(COMMAND_ID,)),
            permissions=("document.read", "command.register"),
        ),
        activate=activate,
    )
