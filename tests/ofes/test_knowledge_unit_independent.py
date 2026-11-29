from __future__ import annotations

from pathlib import Path

import pytest

from services.knowledge import RagBridge, RagService
from weavien.ofes.knowledge_unit import KnowledgeUnit


@pytest.fixture
def standalone(tmp_path):
    service = RagService(tmp_path / "knowledge.sqlite3", tmp_path / "notes.sqlite3")
    bridge = RagBridge()
    bridge.bind(service)
    unit = KnowledgeUnit(bridge)
    unit.start()
    try:
        yield unit, bridge, service
    finally:
        unit.stop()
        bridge.unbind(service)
        service.close()


def _add_weavien_reference(service: RagService, tmp_path: Path):
    source = tmp_path / "weavien.md"
    source.write_text(
        "# Weavien\n\nWeavien 是一个 Markdown-first 个人工作台，整合资料管理、本地 AI 和智能工作辅助。\n",
        encoding="utf-8",
    )
    service.import_reference_text("Weavien", source.read_text(encoding="utf-8"), source_path=str(source))
    return source


def test_independent_match_returns_real_evidence_for_chinese_question(standalone, tmp_path):
    unit, _bridge, service = standalone
    source = _add_weavien_reference(service, tmp_path)
    result = unit.execute("weavien是什么")
    assert result["execution_status"] == "completed"
    assert result["result_status"] == "matched"
    assert result["health_status"] == "healthy"
    assert result["citations"] and result["citations"][0]["path"] == str(source)
    assert "Weavien" in result["citations"][0]["snippet"]


def test_independent_no_match_is_completed_and_keeps_unit_healthy(standalone, tmp_path):
    unit, _bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    result = unit.execute("火星殖民地的量子蛋糕配方")
    assert (result["execution_status"], result["result_status"]) == ("completed", "no_match")
    assert result["health_status"] == "healthy"
    assert unit.state["health"] == "healthy"


def test_legacy_ofes_adapter_does_not_turn_no_match_into_element_fault(standalone, tmp_path):
    from weavien.ofes import InvocationContext
    from weavien.ofes.real_capabilities import real_knowledge_element

    _unit, bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    element = real_knowledge_element(bridge)
    response = element.invoke(
        "knowledge.search", {"topic": "火星殖民地的量子蛋糕配方"},
        InvocationContext(permissions=frozenset({"knowledge.read"})),
    )
    assert response["research"]["status"] == "no_match"
    assert response["research"]["sources"] == []
    assert element.state["health"] == "normal"


def test_chinese_english_mixed_query(standalone, tmp_path):
    unit, _bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    result = unit.execute("Weavien 的 Markdown workspace 是什么")
    assert result["result_status"] == "matched"


def test_multiple_authorized_source_kinds_are_retrieved(standalone, tmp_path):
    unit, _bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    note = tmp_path / "note.md"
    note.write_text("# Weavien 笔记\n\nWeavien workspace 支持 Markdown 写作。", encoding="utf-8")
    service.notes.index_note_file(str(note), "Weavien 笔记", note.read_text(encoding="utf-8"))
    result = unit.execute("Weavien Markdown", {"mode": "mixed"}, {"limit": 10})
    assert result["result_status"] == "matched"
    assert set(result["source_summary"]["by_kind"]) == {"note", "knowledge"}


def test_citations_require_identity_snippet_and_unique_id():
    class InvalidCitationBridge:
        available = True

        def retrieve_diagnostic(self, *_args, **_kwargs):
            return {"ok": True, "code": "ready", "state": {}, "citations": [
                {"citationId": "K1", "sourceKind": "knowledge", "sourceId": "one", "snippet": "evidence"},
                {"citationId": "K1", "sourceKind": "knowledge", "sourceId": "two", "snippet": "duplicate"},
                {"citationId": "K3", "sourceKind": "knowledge", "sourceId": "three", "snippet": ""},
            ]}

    unit = KnowledgeUnit(InvalidCitationBridge())
    unit.start()
    result = unit.execute("evidence")
    assert result["result_status"] == "partial"
    assert [item["citationId"] for item in result["citations"]] == ["K1"]
    assert len(result["diagnostics"]["rejected_citations"]) == 2


def test_source_authorization_can_only_narrow_existing_scope(tmp_path):
    allowed = tmp_path / "allowed"
    denied = tmp_path / "denied"
    allowed.mkdir()
    denied.mkdir()

    class RecordingBridge:
        available = True

        def retrieve_diagnostic(self, mode, query, **_kwargs):
            return {"ok": True, "code": "ready", "state": {}, "citations": [{
                "citationId": "N1", "sourceKind": "note", "sourceId": "doc-1",
                "path": str(allowed / "note.md"), "snippet": query,
            }]}

    unit = KnowledgeUnit(RecordingBridge(), authorized_sources={"mode": "notes", "paths": [allowed]})
    unit.start()
    accepted = unit.execute("authorized", {"mode": "notes", "paths": [allowed]})
    rejected = unit.execute("forbidden", {"mode": "notes", "paths": [denied]})
    assert accepted["result_status"] == "matched"
    assert rejected["execution_status"] == "failed"
    assert rejected["diagnostics"]["code"] == "knowledge_source_scope_not_authorized"


def test_indexing_is_a_business_result_not_a_failure():
    class IndexingBridge:
        available = True

        def retrieve_diagnostic(self, *_args, **_kwargs):
            return {"ok": True, "code": "knowledge_index_in_progress", "citations": [],
                    "state": {"pending": 2}}

    unit = KnowledgeUnit(IndexingBridge())
    unit.start()
    result = unit.execute("weavien是什么")
    assert (result["execution_status"], result["result_status"]) == ("completed", "indexing")
    assert result["health_status"] == "healthy"


def test_database_unavailable_is_explicit_failure():
    class BrokenDatabaseBridge:
        available = True

        def retrieve_diagnostic(self, *_args, **_kwargs):
            return {"ok": False, "code": "knowledge_database_error", "citations": [],
                    "detail": "database disk image is malformed", "state": {}}

    unit = KnowledgeUnit(BrokenDatabaseBridge())
    unit.start()
    result = unit.execute("query")
    assert (result["execution_status"], result["result_status"]) == ("failed", "unavailable")
    assert result["health_status"] == "unavailable"


def test_rag_exception_degrades_then_successful_query_recovers_health():
    class FlakyBridge:
        available = True
        broken = True

        def retrieve_diagnostic(self, *_args, **_kwargs):
            if self.broken:
                raise OSError("temporary read failure")
            return {"ok": True, "code": "knowledge_no_match", "citations": [], "state": {}}

    bridge = FlakyBridge()
    unit = KnowledgeUnit(bridge)
    unit.start()
    assert unit.execute("first")["health_status"] == "degraded"
    bridge.broken = False
    recovered = unit.execute("second")
    assert recovered["result_status"] == "no_match"
    assert unit.state["health"] == "healthy"


def test_pause_and_resume_control_only_unit_acceptance(standalone, tmp_path):
    unit, bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    unit.pause()
    assert unit.execute("weavien是什么")["diagnostics"]["code"] == "knowledge_unit_not_active"
    assert bridge.available is True
    unit.resume()
    assert unit.execute("weavien是什么")["result_status"] == "matched"


def test_stop_then_restart_supports_repeated_queries(standalone, tmp_path):
    unit, bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    assert unit.execute("weavien是什么")["result_status"] == "matched"
    unit.stop()
    assert unit.execute("weavien是什么")["execution_status"] == "failed"
    assert bridge.available is True
    unit.start()
    assert unit.execute("weavien是什么")["result_status"] == "matched"


def test_unit_exit_does_not_close_shared_rag_service(standalone, tmp_path):
    unit, bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    unit.stop()
    assert bridge.available is True
    assert bridge.retrieve_diagnostic("knowledge", "weavien是什么")["code"] == "ready"
    assert service.index_status()["available"] is True


def test_service_unavailable_has_clear_structured_feedback():
    unit = KnowledgeUnit(RagBridge())
    unit.start()
    result = unit.execute("weavien是什么")
    assert result["execution_status"] == "failed"
    assert result["result_status"] == "unavailable"
    assert result["health_status"] == "unavailable"
    assert result["diagnostics"]["code"] == "knowledge_provider_unavailable"


def test_no_ofes_relation_or_composition_is_required(standalone, tmp_path):
    unit, _bridge, service = standalone
    _add_weavien_reference(service, tmp_path)
    assert unit.manifest.dependencies == ()
    assert unit.manifest.operation("knowledge.query").side_effects is False
    result = unit.execute("weavien是什么")
    assert result["result_status"] == "matched"
    assert result["source_summary"]["citation_count"] >= 1
