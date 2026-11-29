"""Built-in official-document type contribution.

Owns source-preserving official title interpretation; delegates DOCX/PDF
rendering to the existing host services. No editor or file-system access.
"""
from __future__ import annotations

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin


def build_official_document_plugin() -> Plugin:
    def activate(context):
        from weavien.product_plugins.official_resources import official_layout, official_template_path, official_preview_css_path
        from weavien.product_plugins.official_resources.title import official_blocks_from_source
        from services.official import OfficialDocumentService
        from weavien.interfaces.offset_space import SourceOffsetSpace, convert_offsets

        context.register_service('document-type.official', {
            'id': 'official',
            'label': '公文',
            'source_to_blocks': official_blocks_from_source,
            'source_preserving': True,
            'layout': official_layout(),
            'template_path': official_template_path,
            'preview_css': official_preview_css_path(),
        })
        # Keep the original review command contract and offset conversions.
        service = OfficialDocumentService()

        def check(document_id, revision, headings=None):
            document = context.documents.read_document(str(document_id))
            if isinstance(revision, bool) or not isinstance(revision, int) or document.revision != revision:
                raise ValueError('revision_mismatch')
            source = document.source.text
            if headings is not None and not isinstance(headings, list):
                raise ValueError('invalid_headings')
            source_headings = convert_offsets(headings, source, direction='in') if headings is not None else None
            result = service.check(source, source_headings)
            converted = convert_offsets(result, source, direction='out')
            space = SourceOffsetSpace(source)
            for original, issue in zip(result.get('issues', []), converted.get('issues', [])):
                issue['locateFrom'] = space.to_utf16(original['locateFrom'])
                issue['locateTo'] = space.to_utf16(original['locateTo'])
            converted['offsetSpace'] = 'utf16'
            return converted

        context.register_command('official.check', check)

    return Plugin(PluginManifest(
        id='weavien.official-document', version='1.2.0', name='公文文档类型',
        type=PluginType.SERVICE,
        contributes=PluginContributions(services=('document-type.official',), commands=('official.check',)),
        permissions=('service.register', 'document.read', 'command.register'),
    ), activate)
