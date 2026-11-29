from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.workspace_identity import WorkspaceIdentity
from services.knowledge.source_registry import KnowledgeSourceRegistry


def test_workspace_identity_is_stable_and_follows_folder_move(tmp_path):
    identity = WorkspaceIdentity()
    original = tmp_path / "workspace"
    original.mkdir()
    first = identity.ensure(original)
    assert (original / ".weavien" / "workspace.json").is_file()

    moved = tmp_path / "renamed-workspace"
    original.rename(moved)
    second = identity.ensure(moved)
    assert first["workspace_id"] == second["workspace_id"]
    assert second["config_path"].startswith(str(moved))


def test_workspace_config_contains_policy_but_not_document_content(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "note.md").write_text("# User content", encoding="utf-8")
    result = WorkspaceIdentity().ensure(root)
    raw = (root / ".weavien" / "workspace.json").read_text(encoding="utf-8")
    assert result["workspace_id"]
    assert "include_as_source" in raw
    assert "User content" not in raw


def test_invalid_workspace_config_is_not_overwritten(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    config = root / ".weavien" / "workspace.json"
    config.parent.mkdir()
    config.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="workspace_config_invalid"):
        WorkspaceIdentity().ensure(root)
    assert config.read_text(encoding="utf-8") == "{broken"


def test_registry_registers_workspace_and_external_folder(tmp_path):
    registry = KnowledgeSourceRegistry(tmp_path / "sources.json")
    workspace = tmp_path / "workspace"
    external = tmp_path / "external"
    workspace.mkdir()
    external.mkdir()
    metadata = WorkspaceIdentity().ensure(workspace)
    first = registry.register_workspace(metadata, workspace)
    again = registry.register_workspace(metadata, workspace)
    ext = registry.register_external_folder(external)
    assert first["source_id"] == again["source_id"]
    assert first["source_type"] == "workspace"
    assert ext["source_type"] == "external_folder"
    assert registry.list_sources()["count"] == 2


def test_workspace_source_cannot_be_removed_but_external_can(tmp_path):
    registry = KnowledgeSourceRegistry(tmp_path / "sources.json")
    workspace = tmp_path / "workspace"
    external = tmp_path / "external"
    workspace.mkdir()
    external.mkdir()
    metadata = WorkspaceIdentity().ensure(workspace)
    ws = registry.register_workspace(metadata, workspace)
    ext = registry.register_external_folder(external)
    assert registry.remove(ws["source_id"])["error"] == "workspace_source_cannot_be_removed"
    assert registry.remove(ext["source_id"])["files_deleted"] is False


def test_host_runtime_creates_workspace_config_when_selected_and_preserves_id_after_move(tmp_path):
    from runtime.host import HostRuntime

    data = tmp_path / "user-data"
    runtime = HostRuntime(data)
    workspace = tmp_path / "project"
    workspace.mkdir()
    runtime.set_workspace_directory(str(workspace))
    first = json.loads((workspace / ".weavien" / "workspace.json").read_text(encoding="utf-8"))
    assert runtime.workspace_snapshot()["workspace"]["workspace_id"] == first["workspace_id"]

    moved = tmp_path / "project-renamed"
    workspace.rename(moved)
    runtime.set_workspace_directory(str(moved))
    second = json.loads((moved / ".weavien" / "workspace.json").read_text(encoding="utf-8"))
    assert second["workspace_id"] == first["workspace_id"]
    assert runtime.workspace_directory() == str(moved)


def test_rag_plugin_registers_active_workspace_as_default_knowledge_source(tmp_path):
    from types import SimpleNamespace
    from services.knowledge import RagBridge
    from weavien.product_plugins.rag_knowledge import build_rag_knowledge_plugin
    from tests.test_rag_workspace_scope_v240 import FakeContext

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "note.md").write_text("# Workspace note\n\nKnowledge source.", encoding="utf-8")
    metadata = WorkspaceIdentity().ensure(workspace)

    class NoteSpace:
        def configured_directory(self):
            return str(workspace)

        def workspace_metadata(self):
            return metadata

        def list_files(self):
            path = workspace / "note.md"
            return [{"path": str(path), "title": path.stem}]

    registry_path = tmp_path / "user-data" / "knowledge" / "sources.json"
    bridge = RagBridge()
    plugin = build_rag_knowledge_plugin(
        tmp_path / "user-data" / "knowledge" / "knowledge.sqlite3",
        notes_db_path=tmp_path / "user-data" / "knowledge" / "notes.sqlite3",
        bridge=bridge, note_space=NoteSpace(), source_registry_path=registry_path,
    )
    context = FakeContext()
    plugin.activate(context)
    try:
        result = json.loads(registry_path.read_text(encoding="utf-8"))
        item = result["sources"]["workspace:" + metadata["workspace_id"]]
        assert item["source_type"] == "workspace"
        assert item["active"] is True
        assert item["source_uri"] == str(workspace.resolve())
        assert "knowledge.sources.list" in context.commands
    finally:
        plugin.dispose()


def test_workspace_knowledge_policy_can_exclude_workspace_from_default_source(tmp_path):
    from runtime.note_space import NoteSpaceProvider
    from runtime.host import HostRuntime

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    runtime = HostRuntime(tmp_path / "user-data")
    runtime.set_workspace_directory(str(workspace))
    config = workspace / ".weavien" / "workspace.json"
    data = json.loads(config.read_text(encoding="utf-8"))
    data["knowledge_policy"]["include_as_source"] = False
    config.write_text(json.dumps(data), encoding="utf-8")
    assert NoteSpaceProvider(runtime).list_files() == []
