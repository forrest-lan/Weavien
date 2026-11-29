"""Built-in product feature plug-in factories.

The application composition root supplies host capabilities and installs these
plugins. This module owns no DocumentStore, window, or editor instance.
"""
from __future__ import annotations

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin


def build_export_plugin(office, sink) -> Plugin:
    """Product plugin owning the document export formats.

    It wraps the *existing* host office implementation instead of reimplementing
    conversion, and exposes the formats through ``PluginRuntime`` contributions.
    The plugin never touches Source: the caller passes the exact text it already
    resolved, so export cannot mutate or re-normalise a document.

    Both capabilities are passed by the composition root so isolated hosts
    cannot accidentally register contributions into the global app runtime.
    """

    def activate_export(context):
        def describe():
            return {'ok': True, 'formats': sink.list()}

        context.register_command('export.list', describe)
        for fmt, label, exporter in (
            ('docx', 'Word 文档 (.docx)', office.export_docx),
            ('html', 'HTML 网页 (.html)', office.export_html),
            ('pdf', 'PDF 文档 (.pdf)', office.export_pdf),
        ):
            context.register_service(f'export.{fmt}', {'format': fmt, 'label': label, 'exporter': exporter})

    return Plugin(PluginManifest(
        id='weavien.export', version='1.0.0', name='导出',
        type=PluginType.SERVICE,
        contributes=PluginContributions(
            commands=('export.list',),
            services=('export.docx', 'export.html', 'export.pdf'),
        ),
        permissions=('command.register', 'service.register'),
    ), activate_export)


def build_workspace_status_plugin() -> Plugin:
    def activate_workspace_status(context):
        def describe(document_id):
            document = context.documents.read_document(str(document_id))
            return {'documentId': document.id, 'title': document.title,
                    'filename': document.filename, 'revision': document.revision,
                    'dirty': document.dirty, 'characters': len(document.source.text)}
        context.register_command('workspace.status', describe)

    return Plugin(PluginManifest(
        id='weavien.workspace-status', version='1.0.0', name='工作区状态',
        type=PluginType.COMMAND,
        contributes=PluginContributions(commands=('workspace.status',)),
        permissions=('document.read', 'command.register'),
    ), activate_workspace_status)

def make_agent_document_verifier(kernel):
    """Keep the local Agent tool bound to the active document and revision.

    This trusted integration guard does not grant plugins direct Store access.
    """
    def verify(document_id, revision):
        if kernel.documents.workspace().active_document_id != document_id:
            raise ValueError('document_mismatch')
        if kernel.documents.document(document_id).revision != revision:
            raise ValueError('revision_mismatch')

    return verify
