"""Built-in product surface declarations (no host or document ownership).

Composition belongs to app.py; only ExtensionRuntime can activate/deactivate
these descriptors. The UI/CM implementation remains in the existing JS Shell.
"""
from __future__ import annotations

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin


def build_surface_plugins() -> tuple[Plugin, Plugin, Plugin]:
    """Declare built-in UI/render surfaces without moving their implementations."""
    def surface(plugin_id, name, kind, contributions, activate, *, requires=()):
        permissions = tuple(permission for permission, keys in (
            ('panel.register', contributions.panels),
            ('renderer.register', contributions.renderers),
        ) if keys)
        return Plugin(PluginManifest(
            id=plugin_id, version='1.0.0', name=name, type=kind,
            requires=requires, contributes=contributions, permissions=permissions,
        ), activate)

    def activate_ai(context): context.register_panel('ai.assistant', {'menu': 'ai', 'surface': 'dock'})
    ai = surface('weavien.ai', 'AI 助手', PluginType.UI,
                 PluginContributions(panels=('ai.assistant',)), activate_ai)
    def activate_official(context): context.register_panel('official.tools', {'menu': 'official', 'surface': 'menu'})
    official = surface('weavien.official-ui', '公文工具', PluginType.UI,
                       PluginContributions(panels=('official.tools',)), activate_official,
                       requires=('weavien.official-document',))
    renderer_ids = ('markdown.core', 'math', 'mindmap', 'mermaid', 'table')

    def activate_renderers(context):
        for renderer_id in renderer_ids:
            context.register_renderer(renderer_id, {'module': renderer_id, 'builtin': True})

    renderers = surface('weavien.renderers', '内置渲染器', PluginType.RENDERER,
                        PluginContributions(renderers=renderer_ids), activate_renderers,
                        requires=('weavien.markdown',))
    return ai, official, renderers

