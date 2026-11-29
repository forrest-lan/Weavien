import json

from services.knowledge import RagBridge, RagService
from tests.ofes.test_v18_real_capabilities import MockAIService, FakeFiles, real_rag
from weavien.ofes.real_capabilities import build_real_workbench


def test_interactive_workbench_requires_explicit_authorization_for_each_relation(tmp_path):
    rag, bridge, source = real_rag(tmp_path)
    try:
        workbench = build_real_workbench(
            bridge, MockAIService(), FakeFiles(), workspace_root=str(tmp_path),
            require_user_authorization=True,
        )
        initial = workbench.present()
        assert not initial["can_execute"]
        proposed = [r for r in initial["relations"] if r["state"] == "proposed"]
        assert len(proposed) == 2
        for relation in proposed:
            result = workbench.action("authorize_relation", {"relation_id": relation["id"]})
            assert result["error"] is None
        ready = workbench.present()
        assert ready["can_execute"]
        assert len(ready["active_units"]) == 3
        executed = workbench.action("execute", {"topic": "OFES autonomous collaboration"})
        assert executed["error"] is None
        research = executed["execution"]["outputs"]["unit.knowledge"]["research"]
        assert research["sources"][0]["path"] == str(source)
        assert executed["execution"]["outputs"]["unit.summary"]["markdown"]
    finally:
        rag.close()


def test_interactive_workbench_document_writer_requires_separate_relation_authorization(tmp_path):
    rag, bridge, _source = real_rag(tmp_path)
    files = FakeFiles()
    try:
        workbench = build_real_workbench(
            bridge, MockAIService(), files, workspace_root=str(tmp_path),
            require_user_authorization=True,
        )
        for relation in list(workbench.present()["relations"]):
            workbench.action("authorize_relation", {"relation_id": relation["id"]})
        workbench.action("execute", {"topic": "OFES evidence-based report"})
        registered = workbench.action("register_document_writer")
        assert any(x["element_id"] == "unit.document-writer" for x in registered["units"])
        suggested = workbench.action("suggest_relations", {"target_element": "unit.document-writer"})
        proposal = next(x for x in suggested["relations"] if x["target"] == "unit.document-writer")
        assert proposal["state"] == "proposed"
        assert not proposal["authorized"]
        denied = workbench.action("save_document", {"path": "report.md", "confirmed": False})
        assert denied["error"]["message"] == "document_save_requires_user_confirmation"
        authorized = workbench.action("authorize_relation", {"relation_id": proposal["id"]})
        assert authorized["error"] is None
        executed = workbench.action("execute", {"topic": "OFES evidence-based report"})
        document = executed["execution"]["outputs"]["unit.document-writer"]["document"]
        assert document["requiresConfirmation"]
        assert "markdown" in document and "drafting" in document
        saved = workbench.action("save_document", {"path": "report.md", "confirmed": True})
        assert saved["error"] is None
        assert len(files.saved) == 1
    finally:
        rag.close()



def test_ai_document_writer_preserves_source_markers_or_falls_back_safely():
    from weavien.ofes.real_capabilities import document_writer_element

    class DraftAI:
        is_mock = False
        class Provider:
            id = "draft-test-provider"
        provider = Provider()
        def status(self):
            return {"provider": "draft-test-provider", "health": {"ok": True, "state": "ready"}}
        def chat(self, messages):
            return {"text": "# 正式报告\\n\\n事实 [N1]。"}

    writer = document_writer_element(DraftAI())
    good = writer.invoke("document.preview", {"markdown": "# 摘要\\n\\n事实 [N1]。"})
    assert good["document"]["drafting"]["ai_assisted"] is True
    assert "[N1]" in good["document"]["markdown"]
    assert good["document"]["requiresConfirmation"] is True

    class BadDraftAI(DraftAI):
        def chat(self, messages):
            return {"text": "# 看起来很完整，但丢了来源标记。"}

    fallback = document_writer_element(BadDraftAI()).invoke(
        "document.preview", {"markdown": "# 摘要\\n\\n事实 [N1]。"})
    assert fallback["document"]["drafting"]["ai_assisted"] is False
    assert fallback["document"]["drafting"]["fallback_reason"] == "citation_marker_validation_failed"
    assert fallback["document"]["markdown"] == "# 摘要\\n\\n事实 [N1]。"



def test_workbench_uses_the_existing_ai_service_instance(tmp_path):
    rag, bridge, _source = real_rag(tmp_path)
    ai = MockAIService()
    try:
        workbench = build_real_workbench(
            bridge, ai, FakeFiles(), workspace_root=str(tmp_path),
            require_user_authorization=True,
        )
        assert workbench.ai_service is ai
        analysis = workbench.elements["unit.analysis"].element
        assert analysis._provider["id"] == "mock-ai-provider"
    finally:
        rag.close()
