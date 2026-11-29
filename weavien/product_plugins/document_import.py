"""Word/WPS DOCX import product plugin.

The plugin owns conversion and destination orchestration only. File selection
is a host capability; note creation remains a DocumentProtocol operation; the
knowledge sources are handled by the separate knowledge plugin.
"""
from __future__ import annotations

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin


def build_document_import_plugin(importer) -> Plugin:
    def activate(context):
        def parse_word(path):
            if not isinstance(path, str) or not path.strip():
                raise ValueError("document_path_required")
            return importer.parse(path)

        context.register_command("document.import.word", parse_word)
        context.register_command("document.import.pdf", parse_word)
        context.register_command("document.import.document", parse_word)
        context.register_command("document.import.text", parse_word)
        context.register_command("document.import.batch", lambda paths: importer.parse_many(paths))
        context.register_integration("document.import", {"surface": "file", "apiVersion": 1})
        context.register_integration("document.import.word", {"surface": "file", "apiVersion": 1})
        context.register_integration("document.import.pdf", {"surface": "file", "apiVersion": 1})
        context.register_integration("document.import.text", {"surface": "file", "apiVersion": 1})
        context.register_integration("document.import.batch", {"surface": "file", "apiVersion": 1})

    return Plugin(PluginManifest(
        id="weavien.document-import", version="0.2.0", name="Word/WPS/PDF 导入",
        type=PluginType.SERVICE,
        contributes=PluginContributions(
            commands=(
                "document.import.word", "document.import.pdf", "document.import.document",
                "document.import.text", "document.import.batch",
            ),
            integrations=("document.import", "document.import.word", "document.import.pdf",
                          "document.import.text", "document.import.batch"),
        ),
        permissions=("command.register", "integration.register"),
    ), activate, user_toggleable=True)
