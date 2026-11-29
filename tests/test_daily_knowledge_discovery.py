"""Daily Knowledge discovery uses the existing read-only product command."""
from pathlib import Path

from services.knowledge import RagService
from weavien.product_plugins.rag_knowledge import build_rag_knowledge_plugin


def test_discovery_is_registered_in_existing_plugin(tmp_path):
    plugin = build_rag_knowledge_plugin(tmp_path / 'knowledge.sqlite3')
    assert 'knowledge.discover_related' in plugin.manifest.contributes.commands


def test_mixed_retrieval_keeps_real_source_and_does_not_write(tmp_path):
    original = tmp_path / '独立主题.md'
    content = '# 个人知识发现\n\n关联已有资料，推动每日写作。'
    original.write_text(content, encoding='utf-8')
    service = RagService(tmp_path / 'reference.sqlite3', tmp_path / 'notes.sqlite3')
    try:
        service.knowledge.import_file(original)
        found = service.retrieve('mixed', '每日写作', limit=5)
        assert found
        assert any(c['path'] == str(original.resolve()) for c in found)
        assert all(c['snippet'] for c in found)
        assert original.read_text(encoding='utf-8') == content
    finally:
        service.close()
