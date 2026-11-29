"""Saved capsules should be searchable through the existing notes index."""
from pathlib import Path
import time

from runtime.host import HostRuntime
from runtime.bridge import RuntimeBridge
from services.knowledge.rag_service import RagBridge, RagService


def test_capsule_save_refreshes_existing_notes_index(tmp_path):
    root = tmp_path / 'app'; root.mkdir()
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    bridge = RuntimeBridge(HostRuntime(root))
    bridge.host.set_workspace_directory(str(workspace))
    rag = RagBridge()
    service = RagService(tmp_path / 'reference.sqlite3', tmp_path / 'notes.sqlite3')
    rag.bind(service)
    bridge.bind_rag(rag)
    try:
        saved = bridge.append_note_capsule('独特灵感锚点八三七：完善知识关联机制')
        assert saved['ok']
        deadline = time.monotonic() + 4
        found = []
        while time.monotonic() < deadline:
            found = rag.retrieve('notes', '独特灵感锚点八三七')
            if found:
                break
            time.sleep(0.04)
        assert found, 'Capsule should enter notes retrieval without manual reindex'
        assert any(item['path'] == str(Path(saved['path']).resolve()) for item in found)
        assert any(item['sourceKind'] == 'note' for item in found)
        saved2 = bridge.append_note_capsule('第二个新增主题：晨间灵感梳理')
        assert saved2['ok']
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            newer = rag.retrieve('notes', '晨间灵感梳理')
            if newer:
                break
            time.sleep(0.04)
        assert newer
    finally:
        rag.unbind(service)
        service.close()


def test_capsule_still_saves_when_knowledge_disabled(tmp_path):
    root = tmp_path / 'app'; root.mkdir()
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    bridge = RuntimeBridge(HostRuntime(root))
    bridge.host.set_workspace_directory(str(workspace))
    rag = RagBridge()  # No active RAG plugin
    bridge.bind_rag(rag)
    saved = bridge.append_note_capsule('离线仍可速记')
    assert saved['ok']
    assert '离线仍可速记' in Path(saved['path']).read_text(encoding='utf-8')
