import time
from pathlib import Path

from runtime import HostRuntime, RuntimeBridge
from runtime.files import FileSystemService
from services.knowledge import RagBridge, RagService
from tests.ofes.test_v18_real_capabilities import MockAIService, real_rag
from weavien.ofes.real_capabilities import build_real_workbench


class Scope:
    def __init__(self, path):
        self.path = path

    def configured_directory(self):
        return str(self.path) if self.path else None


def _empty_bridge(tmp_path, scope):
    service = RagService(tmp_path / "knowledge.sqlite3", tmp_path / "notes.sqlite3")
    bridge = RagBridge()
    bridge.bind(service)
    bridge.bind_workspace(Scope(scope), lambda: {"ok": True, "queued": 0})
    return service, bridge


def _failure_code(presentation):
    error = presentation.get("error") or {}
    detail = error.get("detail") or {}
    execution_error = detail.get("error") or {}
    return execution_error.get("message") or error.get("message") or ""


def test_rag_empty_results_distinguish_scope_index_and_no_match(tmp_path):
    no_scope_service, no_scope = _empty_bridge(tmp_path / "no-scope", None)
    empty_service, empty_index = _empty_bridge(tmp_path / "empty", tmp_path)
    matched_service, indexed, _source = real_rag(tmp_path / "indexed")
    indexed.bind_workspace(Scope(tmp_path), lambda: {"ok": True})
    try:
        no_scope_result = build_real_workbench(
            no_scope, MockAIService(), FileSystemService(), workspace_root=str(tmp_path)
        ).action("execute", {"topic": "missing"})
        assert "knowledge_scope_unavailable" in _failure_code(no_scope_result)

        empty_result = build_real_workbench(
            empty_index, MockAIService(), FileSystemService(), workspace_root=str(tmp_path)
        ).action("execute", {"topic": "missing"})
        assert "knowledge_index_empty" in _failure_code(empty_result)

        no_match_result = build_real_workbench(
            indexed, MockAIService(), FileSystemService(), workspace_root=str(tmp_path)
        ).action("execute", {"topic": "term-that-does-not-exist-anywhere"})
        assert "knowledge_no_match" in _failure_code(no_match_result)
    finally:
        no_scope_service.close()
        empty_service.close()
        matched_service.close()


def test_report_preview_does_not_write_and_overwrite_needs_separate_confirmation(tmp_path):
    rag, bridge, _source = real_rag(tmp_path)
    target = tmp_path / "report.md"
    target.write_text("original", encoding="utf-8")
    try:
        workbench = build_real_workbench(
            bridge, MockAIService(), FileSystemService(), workspace_root=str(tmp_path))
        assert workbench.action("execute", {"topic": "OFES relationships"})["error"] is None

        preview = workbench.action("preview_save", {"path": "report.md"})
        assert preview["save"]["exists"] is True
        assert preview["save"]["requiresOverwriteConfirmation"] is True
        assert target.read_text(encoding="utf-8") == "original"

        denied = workbench.action("save_document", {
            "path": "report.md", "confirmed": True, "overwrite": False})
        assert denied["error"]["message"] == "document_overwrite_requires_user_confirmation"
        assert target.read_text(encoding="utf-8") == "original"

        saved = workbench.action("save_document", {
            "path": "report.md", "confirmed": True, "overwrite": True})
        assert saved["error"] is None and saved["save"]["saved"] is True
        assert "## 核心事实" in target.read_text(encoding="utf-8")
    finally:
        rag.close()


def test_assistant_async_task_reports_python_composition_progress(tmp_path):
    rag, rag_bridge, _source = real_rag(tmp_path)
    host = HostRuntime(tmp_path / "runtime-data")
    bridge = RuntimeBridge(host)
    bridge.bind_ofes(build_real_workbench(
        rag_bridge, MockAIService(), FileSystemService(), workspace_root=str(tmp_path)))
    try:
        started = bridge.ofes_collaboration_start("OFES relationships", [], True)
        assert started["ok"] and started["state"] == "running"
        for _ in range(200):
            status = bridge.ofes_collaboration_status(started["taskId"])
            if status["state"] != "running":
                break
            time.sleep(0.01)
        assert status["state"] == "completed", status
        assert [item["element_id"] for item in status["presentation"]["progress"]] == [
            "unit.knowledge", "unit.analysis", "unit.summary"]
        assert all(item["status"] == "completed"
                   for item in status["presentation"]["progress"])
    finally:
        rag.close()
        host.ai.shutdown()


def test_workbench_marks_missing_workspace_scope_not_ready_and_blocks_execute(tmp_path):
    service, bridge = _empty_bridge(tmp_path / "missing-scope", None)
    try:
        workbench = build_real_workbench(
            bridge, MockAIService(), FileSystemService(), workspace_root=lambda: "")
        state = workbench.present()
        assert state["can_execute"] is False
        assert state["knowledge_scope"]["available"] is False
        assert state["knowledge_scope"]["code"] == "knowledge_scope_unavailable"
        result = workbench.action("execute", {"topic": "workspace scope preflight"})
        assert result["error"]["message"] == "knowledge_scope_unavailable"
        assert result["execution"] is None
    finally:
        service.close()


def test_workbench_allows_explicit_workspace_scope(tmp_path):
    folder = tmp_path / "workspace"
    folder.mkdir()
    (folder / "notes.md").write_text("# Notes\n\nA scoped knowledge note.", encoding="utf-8")
    service, bridge = _empty_bridge(tmp_path / "with-scope", folder)
    try:
        # Index the selected folder through the existing plugin callback contract.
        bridge.refresh_workspace()
        service.wait_for_notes(5)
        workbench = build_real_workbench(
            bridge, MockAIService(), FileSystemService(), workspace_root=lambda: str(folder))
        state = workbench.present()
        assert state["knowledge_scope"]["available"] is True
        assert state["knowledge_scope"]["path"] == str(folder)
        assert state["can_execute"] is True
    finally:
        service.close()
