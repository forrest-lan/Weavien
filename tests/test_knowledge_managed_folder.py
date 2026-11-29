"""Imported knowledge files live apart from the writing workspace."""
from pathlib import Path
import pytest
from weavien.core.kernel import WeavienKernel
from weavien.core.workspace import DocumentWorkspace
from weavien.product_plugins.rag_knowledge import build_rag_knowledge_plugin


def test_import_copy_duplicate_and_remove_index_only(tmp_path):
    initial = tmp_path / 'external'
    initial.mkdir()
    original = initial / '主题.md'
    original.write_text('# 写作的知识关联\n\n跨笔记知识发现与关联。', encoding='utf-8')
    managed = tmp_path / 'private' / 'knowledge' / 'sources'
    kernel = WeavienKernel(DocumentWorkspace('# Test'))
    plugin = build_rag_knowledge_plugin(tmp_path/'private'/'knowledge'/'index.sqlite3', imported_sources_dir=managed)
    kernel.plugins.install(plugin, grants=plugin.manifest.permissions)
    kernel.plugins.activate(plugin.manifest.id)
    try:
        first = kernel.plugins.run_command('knowledge.import_file', str(original))
        assert Path(first['managedPath']).parent == managed.resolve()
        assert first['sourceCopied'] is True
        assert original.exists() and original.read_text(encoding='utf-8').startswith('# 写作')
        second = kernel.plugins.run_command('knowledge.import_file', str(original))
        assert second['managedPath'] == first['managedPath']
        assert second['sourceCopied'] is False
        original.write_text('# 新文章\n\n不同的知识内容。', encoding='utf-8')
        third = kernel.plugins.run_command('knowledge.import_file', str(original))
        assert third['managedPath'] != first['managedPath']
        assert Path(first['managedPath']).exists()
        assert kernel.plugins.run_command('knowledge.list_sources')['sources']
        kernel.plugins.run_command('knowledge.remove_source', first['sourceId'])
        assert Path(first['managedPath']).exists()
    finally:
        kernel.plugins.deactivate(plugin.manifest.id)


def test_import_rejects_unsupported(tmp_path):
    bad = tmp_path/'bad.exe'; bad.write_bytes(b'hello')
    kernel = WeavienKernel(DocumentWorkspace('# Test'))
    plugin = build_rag_knowledge_plugin(tmp_path/'index.sqlite3', imported_sources_dir=tmp_path/'sources')
    kernel.plugins.install(plugin, grants=plugin.manifest.permissions)
    kernel.plugins.activate(plugin.manifest.id)
    try:
        with pytest.raises(ValueError, match='仅支持'):
            kernel.plugins.run_command('knowledge.import_file', str(bad))
    finally:
        kernel.plugins.deactivate(plugin.manifest.id)


def test_knowledge_panel_reuses_existing_operation_commands():
    root = Path(__file__).resolve().parents[1]
    panel = (root / 'js' / 'plugins' / 'knowledge_library_panel.js').read_text(encoding='utf-8')
    for command in (
        'knowledge.import_file',
        'knowledge.index_folder_start',
        'knowledge.index_status',
        'knowledge.list_sources',
        'knowledge.search',
        'knowledge.remove_source',
        'knowledge.organize_fragments',
        'notes.reindex',
    ):
        assert command in panel
    assert '原始文件不会被删除' in panel
