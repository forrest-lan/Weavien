import json

from services.knowledge import RagBridge, RagService
from weavien.ofes import FunctionalElement
from weavien.ofes.presentation import OutputView, PresentationManifest
from weavien.ofes.real_capabilities import build_real_workbench
from weavien.ofes.workbench import WorkbenchElement


class MockAIService:
    """Explicit contract mock: this is not a real model result."""
    is_mock = True

    class Provider:
        id = "mock-ai-provider"

    provider = Provider()

    def status(self):
        return {"provider": "mock-ai-provider", "loaded": True,
                "health": {"ok": True, "state": "mock-ready"}}

    def chat(self, messages):
        supplied = json.loads(messages[-1]["content"])
        citation = supplied["sources"][0]["citationId"]
        return {"text": json.dumps({
            "facts": [
                {"statement": "OFES uses explicit relationships.", "citations": [citation]},
                {"statement": "This uncited model claim is not a fact.", "citations": ["BAD"]},
            ],
            "inferences": [{"statement": "More units may compose later.", "citations": [citation]}],
            "relationships": ["Capabilities are connected by contracts."],
            "open_questions": ["How should long-running units report progress?"],
        }), "status": self.status()}


class FakeFiles:
    def __init__(self):
        self.saved = []

    def save_markdown(self, path, content):
        self.saved.append((path, content))
        return {"ok": True, "path": path}


def real_rag(tmp_path):
    service = RagService(tmp_path / "knowledge.sqlite3", tmp_path / "notes.sqlite3")
    source = tmp_path / "source.md"
    source.write_text("# OFES\n\nOFES uses explicit relationships between autonomous units.", encoding="utf-8")
    service.import_reference_text("OFES source", source.read_text(encoding="utf-8"),
                                  source_path=str(source), parser_version="test:real-rag")
    bridge = RagBridge()
    bridge.bind(service)
    return service, bridge, source


def test_real_rag_interface_preserves_source_trace_and_summary_separates_claims(tmp_path):
    rag, bridge, source = real_rag(tmp_path)
    try:
        workbench = build_real_workbench(bridge, MockAIService(), FakeFiles(),
                                         workspace_root=str(tmp_path))
        state = workbench.action("execute", {"topic": "OFES relationships"})
        assert state["error"] is None
        research = state["execution"]["outputs"]["unit.knowledge"]["research"]
        assert research["provider"] == "weavien.rag-knowledge"
        assert research["sources"][0]["path"] == str(source)
        assert research["sources"][0]["snippet"]
        assert isinstance(research["sources"][0]["score"], float)
        analysis = state["execution"]["outputs"]["unit.analysis"]["analysis"]
        assert analysis["provider"] == {
            "id": "mock-ai-provider", "mock": True, "realModelOutput": False,
            "inferenceSucceeded": True, "structuredValidated": True,
            "recoveryApplied": False}
        assert len(analysis["facts"]) == 1
        assert analysis["facts"][0]["citations"] == [research["sources"][0]["citationId"]]
        assert any(x.get("reason") == "model_fact_without_valid_source"
                   for x in analysis["inferences"])
        markdown = state["execution"]["outputs"]["unit.summary"]["markdown"]
        assert "## 核心事实" in markdown and "## AI 推断" in markdown
        assert "## 原始资料" in markdown and str(source) in markdown
        assert state["data_sources"][0]["path"] == str(source)
        assert len(state["transfers"]) == 2
    finally:
        rag.close()


def test_ai_analysis_retries_invalid_json_once_with_a_bounded_repair_prompt(tmp_path):
    class RepairingAI(MockAIService):
        def __init__(self):
            self.calls = 0

        def chat(self, messages):
            self.calls += 1
            if self.calls == 1:
                return {"text": '{"facts":[', "status": self.status()}
            return {"text": json.dumps({
                "facts": [{"statement": "OFES uses relationships.", "citations": ["K1"]}],
                "inferences": [], "uncertainties": [], "conflicts": [], "risks": [],
                "relationships": [], "open_questions": [],
            }), "status": self.status()}

    rag, bridge, _source = real_rag(tmp_path)
    ai = RepairingAI()
    try:
        result = build_real_workbench(
            bridge, ai, FakeFiles(), workspace_root=str(tmp_path)
        ).action("execute", {"topic": "OFES relationships"})
        provider = result["execution"]["outputs"]["unit.analysis"]["analysis"]["provider"]
        assert result["error"] is None
        assert ai.calls == 2
        assert provider["recoveryApplied"] is True
        assert provider["structuredValidated"] is True
    finally:
        rag.close()


def test_fourth_unit_registers_matches_and_evolves_without_core_change(tmp_path):
    rag, bridge, _source = real_rag(tmp_path)
    try:
        workbench = build_real_workbench(bridge, MockAIService(), FakeFiles(),
                                         workspace_root=str(tmp_path))
        registered = workbench.action("register_document_writer")
        writer = next(x for x in registered["units"] if x["element_id"] == "unit.document-writer")
        assert not writer["active"] and writer["capabilities"] == [
            "document.draft", "citation.preservation-check", "user-confirmed-write"]
        suggested = workbench.action("suggest_relations", {"target_element": "unit.document-writer"})
        proposal = next(r for r in suggested["relations"] if r["target"] == "unit.document-writer")
        assert proposal["state"] == "proposed" and not proposal["authorized"]
        authorized = workbench.action("authorize_relation", {"relation_id": proposal["id"]})
        assert authorized["topology"][-1] == "unit.document-writer"
        executed = workbench.action("execute", {"topic": "OFES relationships"})
        assert executed["execution"]["outputs"]["unit.document-writer"]["document"]["status"] == "preview"
        suspended = workbench.action("suspend_relation", {"relation_id": proposal["id"]})
        assert "unit.document-writer" not in suspended["active_units"]
        resumed = workbench.action("resume_relation", {
            "relation_id": proposal["id"], "authorized": True})
        assert "unit.document-writer" in resumed["active_units"]
        dissolved = workbench.action("dissolve_relation", {"relation_id": proposal["id"]})
        assert "unit.document-writer" not in dissolved["active_units"]
        assert any(x["element_id"] == "unit.document-writer" for x in dissolved["units"])
    finally:
        rag.close()


def test_compatible_replacement_preserves_composition(tmp_path):
    rag, bridge, _source = real_rag(tmp_path)
    try:
        workbench = build_real_workbench(bridge, MockAIService(), FakeFiles(),
                                         workspace_root=str(tmp_path))
        old = workbench.elements["unit.analysis"]

        def replacement(payload):
            research = payload["research"]
            return {"analysis": {
                "topic": research["topic"], "facts": [],
                "inferences": [{"statement": "replacement", "citations": []}],
                "relationships": [], "openQuestions": [],
                "sources": research["sources"],
                "provider": {"id": "replacement-mock", "mock": True,
                             "realModelOutput": False}, "status": "ready",
            }}

        element = FunctionalElement(old.element.manifest, {"analysis.run": replacement},
                                    provider={"id": "replacement-mock", "mock": True})
        workbench.replace_element(WorkbenchElement(element, old.presentation))
        result = workbench.action("execute", {"topic": "OFES relationships"})
        analysis = result["execution"]["outputs"]["unit.analysis"]["analysis"]
        assert analysis["provider"]["id"] == "replacement-mock"
        assert result["execution"]["outputs"]["unit.summary"]["markdown"]
    finally:
        rag.close()


def test_save_requires_confirmation_and_uses_existing_file_service(tmp_path):
    rag, bridge, _source = real_rag(tmp_path)
    files = FakeFiles()
    try:
        workbench = build_real_workbench(bridge, MockAIService(), files,
                                         workspace_root=str(tmp_path))
        workbench.action("execute", {"topic": "OFES relationships"})
        denied = workbench.action("save_document", {
            "path": "summary.md", "confirmed": False})
        assert denied["error"]["message"] == "document_save_requires_user_confirmation"
        assert files.saved == []
        saved = workbench.action("save_document", {
            "path": "summary.md", "confirmed": True})
        assert saved["error"] is None and len(files.saved) == 1
        assert files.saved[0][0] == str(tmp_path / "summary.md")
    finally:
        rag.close()


def test_unavailable_real_resources_are_reported_without_fake_results(tmp_path):
    class OfflineAI(MockAIService):
        is_mock = False
        def status(self):
            return {"provider": "llama.cpp", "loaded": False,
                    "health": {"ok": False, "state": "unconfigured"}}

    workbench = build_real_workbench(RagBridge(), OfflineAI(), FakeFiles(),
                                     workspace_root=str(tmp_path))
    state = workbench.present()
    assert state["degraded"] and not state["can_execute"]
    knowledge = next(x for x in state["units"] if x["element_id"] == "unit.knowledge")
    analysis = next(x for x in state["units"] if x["element_id"] == "unit.analysis")
    assert knowledge["status"]["availability"]["reason"] == "knowledge_provider_unavailable"
    assert analysis["status"]["availability"]["reason"] == "ai_model_not_loaded"
    result = workbench.action("execute", {"topic": "must not fabricate"})
    assert result["execution"] is None
    assert result["error"]["message"] == "composition_inputs_or_resources_unavailable"


def test_main_application_can_share_one_ofes_runtime_across_adapters(tmp_path):
    from weavien.ofes.weavien_adapters import build_weavien_ofes_runtime
    from tests.ofes.test_weavien_adapters import FakeWorkspace, FakeAI, FakeFileService

    runtime = build_weavien_ofes_runtime(
        FakeWorkspace(), FakeAI(), FakeFileService(), workspace_root=str(tmp_path)
    )
    workbench = build_real_workbench(
        RagBridge(), MockAIService(), FakeFileService(),
        workspace_root=str(tmp_path), runtime=runtime,
    )

    assert workbench.coordinator.base is runtime.coordinator
    assert workbench.endpoints is runtime.endpoints
    assert workbench.registry is runtime.registry
    assert {"unit.knowledge", "unit.analysis", "unit.summary"}.issubset(
        set(runtime.registry.element_ids)
    )

    # A separate host composition shares the authoritative coordinator but
    # must not leak its topology into this workbench's presentation.
    host_composition = runtime.create_summary_composition(authorized=True)
    assert all(not element_id.startswith("weavien.")
               for element_id in workbench.present()["topology"])
    host_composition.dissolve()

    workbench.action("register_document_writer")
    assert "unit.document-writer" in runtime.registry.element_ids
    assert runtime.coordinator.manifest("unit.document-writer").name == "Document Writer"
