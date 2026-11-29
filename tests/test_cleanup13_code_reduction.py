from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_removed_modules_are_consolidated_at_feature_owners():
    removed = [
        "js/api/renderer_extensions.js",
        "js/shell/history_commands.js",
        "js/shell/search_commands.js",
        "js/shell/ai_settings_dialog.js",
        "js/shell/native_history.js",
        "js/shell/export_service.js",
        "js/shell/external_file_sync.js",
        "js/host/runtime_client.js",
        "js/editor/index.js",
        "js/editor/cm/cm_config_tokens.js",
        "js/shell/document_layout.js",
        "js/shell/theme_controller.js",
        "js/editor/cm/cm_config_theme.js",
        "js/editor/cm/paste_normalizer.js",
        "js/editor/cm/search_locale.js",
        "js/render/inline_content.js",
        "js/render/mermaid_renderer.js",
        "js/render/mermaid_editor_renderer.js",
        "js/render/mermaid_offline_engine.js",
        "js/render/mermaid_frame_sizing.js",
        "services/importer/word.py",
        "services/official/service.py",
        "weavien/extensions/markdown/plugin.py",
        "weavien/extensions/org/plugin.py",
    ]
    assert [name for name in removed if (ROOT / name).exists()] == []


def test_feature_owners_export_the_consolidated_contracts():
    registry = (ROOT / "js/render/registry.js").read_text(encoding="utf-8")
    assert "export function exposeRendererExtensionAPI" in registry
    assert "class RendererExtensionAPI" not in registry
    commands = (ROOT / "js/shell/format_commands.js").read_text(encoding="utf-8")
    assert "export function createHistoryMenu" in commands
    assert "export function installShellShortcuts" in commands
    assert "export function installNativeHistoryBridge" in commands
    assert "export function createExportService" in (ROOT / "js/shell/markdown_printer.js").read_text(encoding="utf-8")
    assert "export function createEditorRuntime" in (ROOT / "js/editor/cm/editor_client.js").read_text(encoding="utf-8")
    assert "export function createAISettingsDialog" in (ROOT / "js/shell/ai_dialog.js").read_text(encoding="utf-8")
    assert "export async function createHostRuntimeClient" in (ROOT / "js/host/direct_bridge_client.js").read_text(encoding="utf-8")
    search = (ROOT / "js/shell/folder_search.js").read_text(encoding="utf-8")
    assert "export function createSearchCommands" in search
    layout = (ROOT / "js/shell/pane_resizer.js").read_text(encoding="utf-8")
    assert "export function applyDocumentLayout" in layout
    mermaid = (ROOT / "js/render/mermaid.js").read_text(encoding="utf-8")
    for name in ("loadOfflineMermaid", "renderMermaidSvg", "applyMermaidFrameSizing", "registerMermaidRenderer"):
        assert f"export " in mermaid and name in mermaid
    main = (ROOT / "js/main.js").read_text(encoding="utf-8")
    assert "from \"./render/mermaid.js\"" in main
    assert "external_file_sync" not in main
    assert 'runtime.call("file_sync_state"' in main
    assert 'runtime.call("file_sync_apply"' in main
    bridge = (ROOT / "runtime/services/file_sync.py").read_text(encoding="utf-8")
    assert "class ExternalFileSyncService" in bridge
    assert "class RuntimeFileSyncMixin" in bridge


def test_public_python_import_paths_remain_behavioral():
    from services.importer import WordImportService
    from services.official import OfficialDocumentService
    from weavien.extensions.markdown import build_markdown_plugin
    from weavien.extensions.org import build_org_plugin

    assert WordImportService.__name__ == "MarkItDownImportService"
    assert OfficialDocumentService().check("# 标题\n")["ok"] is True
    assert build_markdown_plugin().manifest.id == "weavien.markdown"
    assert build_org_plugin().manifest.id == "weavien.org"


def test_ai_defaults_are_owned_by_the_python_service():
    from services.ai.model_service import AIService

    snapshot = AIService().config_snapshot()
    assert snapshot["defaults"] == AIService.DEFAULT_CONFIG
    assert snapshot["config"]["provider"] == snapshot["defaults"]["provider"]


def test_bridge_builders_target_the_consolidated_mermaid_module():
    for name in ("tools/build_bridge_assets_cli.py", "tools/build_bridge_assets.cjs"):
        source = (ROOT / name).read_text(encoding="utf-8")
        assert "mermaid_offline_engine" not in source
        assert "mermaid.js" in source or "mermaid\\.js" in source


def test_entry_composition_no_longer_wraps_the_export_plugin_factory():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "def build_export_plugin(" not in app
    assert "build_export_plugin(_RUNTIME.office, _RUNTIME.exports)" in app



def _file_sync_fixture(tmp_path):
    from runtime.services.file_sync import ExternalFileSyncService

    path = tmp_path / "note.md"
    path.write_text("external", encoding="utf-8")
    events = []
    document = {
        "documentId": "doc-1", "path": str(path), "text": "local",
        "revision": 1, "savedRevision": 1, "dirty": False,
    }

    class Files:
        def file_signature(self, value):
            return {"ok": True, "exists": True, "signature": "sig-1"}

        def read_markdown_text(self, value):
            return {"ok": True, "text": "external", "path": str(path)}

    class Documents:
        def __init__(self):
            self.reloaded = []

        def document_list(self):
            return {"ok": True, "documents": [dict(document)], "activeDocumentId": "doc-1"}

        def document_reload_external(self, document_id, text, path_value, revision):
            self.reloaded.append((document_id, text, path_value, revision))
            document.update(text=text, revision=revision + 1, savedRevision=revision + 1)
            return {"ok": True, "snapshot": dict(document)}

    documents = Documents()
    service = ExternalFileSyncService(Files(), documents, lambda name, payload: events.append((name, payload)))
    return service, documents, events


def test_python_file_sync_detects_and_applies_clean_external_change(tmp_path):
    service, documents, events = _file_sync_fixture(tmp_path)
    changes = service.scan_once()
    assert [item["documentId"] for item in changes] == ["doc-1"]
    assert events[-1][0] == "file:externalChanged"
    result = service.apply_pending("doc-1")
    assert result["applied"] is True
    assert documents.reloaded == [("doc-1", "external", str(tmp_path / "note.md"), 1)]
    assert events[-1][0] == "file:externalReloaded"


def test_python_file_sync_defers_while_renderer_has_uncommitted_edits(tmp_path):
    service, documents, events = _file_sync_fixture(tmp_path)
    service.update_renderer_state("doc-1", True)
    changes = service.scan_once()
    assert changes == []
    assert ("file:externalConflict", {"documentId": "doc-1", "path": str(tmp_path / "note.md")}) in events
    assert service.apply_pending("doc-1")["deferred"] is True
    assert documents.reloaded == []
