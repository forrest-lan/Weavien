"""A real panel + Agent-tool plugin built only from public capabilities."""
from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import AgentTool, Plugin
from .document_statistics import calculate_statistics

PLUGIN_ID = 'example.document-insights'
PANEL_ID = 'example.document-insights.panel'
TOOL_ID = 'example.document-insights.statistics'


def create_plugin():
    def activate(context):
        context.register_panel(PANEL_ID, {
            'title': '文档统计', 'surface': 'sidebar', 'command': 'example.document-statistics.show',
            'context': 'activeDocument',
        })

        async def statistics(_arguments, binding):
            document_id = binding.get('documentId')
            document = context.documents.read_document(str(document_id))
            return {'documentId': document.id, 'revision': document.revision,
                    **calculate_statistics(document.source.text)}

        context.register_tool(TOOL_ID, AgentTool(
            id=TOOL_ID, name='Document statistics',
            description='Read statistics for the revision-bound active document.',
            parameters={'type': 'object', 'properties': {}, 'additionalProperties': False},
            permissions=('document.read',), handler=statistics, binding='revision',
        ))

    return Plugin(PluginManifest(
        id=PLUGIN_ID, version='1.0.0', name='文档洞察', type=PluginType.UI,
        requires=('example.document-statistics',),
        contributes=PluginContributions(panels=(PANEL_ID,), tools=(TOOL_ID,)),
        permissions=('document.read', 'workspace.read', 'panel.register', 'tool.register', 'document.events', 'settings.access'),
        settings={'type': 'object', 'properties': {'showParagraphs': {'type': 'boolean', 'default': True}}},
    ), activate, user_toggleable=True)
