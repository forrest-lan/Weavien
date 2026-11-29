"""Built-in read-only document tools; no demo UI contribution."""
from services.document_metrics import calculate_statistics
from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import AgentTool, Plugin


def create_plugin() -> Plugin:
    def activate(context):
        async def statistics(_arguments, binding):
            document = context.documents.read_document(str(binding.get('documentId')))
            return {
                'documentId': document.id, 'revision': document.revision,
                **calculate_statistics(document.source.text),
            }

        context.register_tool('document.statistics', AgentTool(
            id='document.statistics', name='Document statistics',
            description='Read statistics for the revision-bound active document.',
            parameters={'type': 'object', 'properties': {}, 'additionalProperties': False},
            permissions=('document.read',), handler=statistics, binding='revision',
        ))

    return Plugin(PluginManifest(
        id='weavien.document-tools', version='1.0.0', name='文档工具',
        type=PluginType.SERVICE,
        contributes=PluginContributions(tools=('document.statistics',)),
        permissions=('document.read', 'tool.register'),
    ), activate)
