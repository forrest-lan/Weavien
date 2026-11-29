from pathlib import Path

import pytest

from runtime.files import FileSystemService
from weavien.ofes.weavien_adapters import build_weavien_ofes_runtime
from runtime.bridge import RuntimeBridge


class Snapshot:
    text = "project risk evidence"
    revision = 3
    path = "risk.md"


class Workspace:
    def snapshot(self, document_id):
        assert document_id == "doc-1"
        return Snapshot()


class AI:
    def __init__(self):
        self.calls = []

    def complete(self, prompt, *, system=None):
        self.calls.append((prompt, system))
        return {"ok": True, "text": "risk analysis"}


class RAG:
    def retrieve(self, mode, query, *, limit=6):
        return [{"id": "N1", "title": "Risk log", "path": "risk.md",
                 "snippet": "schedule risk", "sourceKind": "note"}]


def test_gateway_discovers_and_directly_invokes_shared_ai_instance():
    ai = AI()
    events = []
    runtime = build_weavien_ofes_runtime(
        Workspace(), ai, FileSystemService(), knowledge_service=RAG(),
        event_sink=lambda name, payload: events.append((name, payload)))

    operations = {operation["id"] for item in runtime.gateway.discover()
                  for operation in item["operations"]}
    assert {"ai.generate", "ai.rewrite", "ai.analyse", "ai.continue",
            "ai.summarize", "knowledge.search", "knowledge.retrieve",
            "knowledge.cite", "knowledge.context"}.issubset(operations)
    assert runtime.gateway.direct("ai.analyse", {"content": "facts"}) == {
        "analysis": "risk analysis"}
    assert len(ai.calls) == 1
    assert [payload["type"] for name, payload in events if name == "ofes:event"] == [
        "operation.started", "operation.completed"]


def test_rag_citation_ids_survive_gateway():
    runtime = build_weavien_ofes_runtime(
        Workspace(), AI(), FileSystemService(), knowledge_service=RAG())
    result = runtime.gateway.direct("knowledge.cite", {
        "mode": "mixed", "query": "risk", "limit": 5})
    assert result["citations"][0] == {
        "id": "N1", "title": "Risk log", "path": "risk.md",
        "snippet": "schedule risk"}


def test_file_mutations_require_confirmation_and_use_existing_service(tmp_path):
    service = FileSystemService()
    runtime = build_weavien_ofes_runtime(
        Workspace(), AI(), service, workspace_root=str(tmp_path))
    gateway = runtime.gateway
    with pytest.raises(PermissionError, match="explicit_file_confirmation_required"):
        gateway.direct("file.create", {
            "parent": str(tmp_path), "name": "report.md", "confirmed": False},
            permissions=("workspace.create",))

    created = gateway.direct("file.create", {
        "parent": str(tmp_path), "name": "report.md", "confirmed": True},
        permissions=("workspace.create",))
    path = created["result"]["path"]
    gateway.direct("file.write", {
        "path": path, "content": "# Report", "overwrite": True, "confirmed": True},
        permissions=("workspace.write",))
    assert Path(path).read_text(encoding="utf-8") == "# Report"


def test_existing_ai_bridge_requires_authorization_before_real_composition(tmp_path):
    from tests.ofes.test_v18_real_capabilities import MockAIService, FakeFiles, real_rag
    from weavien.ofes.real_capabilities import build_real_workbench

    rag, rag_bridge, source = real_rag(tmp_path)
    try:
        bridge = RuntimeBridge.__new__(RuntimeBridge)
        bridge._ofes = build_real_workbench(
            rag_bridge, MockAIService(), FakeFiles(), workspace_root=str(tmp_path),
            require_user_authorization=True)
        plan = bridge.ofes_collaboration_plan("OFES relationships")
        assert plan["ok"] and len(plan["relations"]) == 2
        assert plan["steps"] and all(item["elementId"] for item in plan["steps"])
        assert all(item["elementId"] for item in plan["participants"])
        denied = bridge.ofes_collaboration_execute(
            plan["goal"], [item["id"] for item in plan["relations"]], False)
        assert denied == {"ok": False, "error": "composition_authorization_required"}
        executed = bridge.ofes_collaboration_execute(
            plan["goal"], [item["id"] for item in plan["relations"]], True)
        assert executed["ok"], executed
        research = executed["presentation"]["execution"]["outputs"]["unit.knowledge"]["research"]
        assert research["sources"][0]["path"] == str(source)
        assert executed["presentation"]["execution"]["outputs"]["unit.summary"]["markdown"]
    finally:
        rag.close()

