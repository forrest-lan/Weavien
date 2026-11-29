"""2.4.0: workspace-scoped note retrieval and honest RAG error classification."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from services.knowledge import RagBridge, RagService
from weavien.product_plugins.rag_knowledge import build_rag_knowledge_plugin


class FakeContext:
    def __init__(self):
        self.commands = {}
        self.tools = {}
        self.panels = {}
        self.services = {}
        self.subscriptions = {}
        self.documents = SimpleNamespace(
            workspace=lambda: SimpleNamespace(documents=[]))

    def register_service(self, key, value):
        self.services[key] = value

    def register_command(self, name, handler):
        self.commands[name] = handler

    def register_tool(self, name, tool):
        self.tools[name] = tool

    def register_panel(self, name, panel):
        self.panels[name] = panel

    def subscribe(self, event, handler):
        self.subscriptions.setdefault(event, []).append(handler)


class NoteSpace:
    def __init__(self):
        self.directory = None

    def configured_directory(self):
        return self.directory

    def list_files(self):
        if not self.directory:
            return []
        root = Path(self.directory)
        return [{"path": str(path), "title": path.stem}
                for path in sorted(root.rglob("*.md"))]


@pytest.fixture()
def knowledge(tmp_path):
    space = NoteSpace()
    bridge = RagBridge()
    plugin = build_rag_knowledge_plugin(
        tmp_path / "knowledge.sqlite3", notes_db_path=tmp_path / "notes.sqlite3",
        bridge=bridge, note_space=space,
    )
    context = FakeContext()
    plugin.activate(context)
    try:
        yield SimpleNamespace(plugin=plugin, bridge=bridge, space=space,
                              context=context, root=tmp_path)
    finally:
        plugin.dispose()


def _workspace(root: Path, name: str, text: str) -> Path:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    note = folder / f"{name}.md"
    note.write_text(text, encoding="utf-8")
    return folder


def test_switching_workspace_drops_previous_workspace_notes(knowledge):
    root = knowledge.root
    alpha = _workspace(root, "alpha", "# Alpha\n\nalphaonlyterm 旧工作区资料。")
    beta = _workspace(root, "beta", "# Beta\n\nbetaonlyterm 新工作区资料。")
    knowledge.space.directory = str(alpha)
    first = knowledge.context.commands["notes.reindex"]()
    assert first["queued"] == 1
    knowledge.context.services["knowledge.provider"].wait_for_notes(5)
    assert knowledge.bridge.diagnostics()["scope"] == str(alpha.resolve())
    knowledge.bridge.retrieve_diagnostic("notes", "alphaonlyterm")
    assert knowledge.bridge.retrieve("notes", "alphaonlyterm")

    knowledge.space.directory = str(beta)
    second = knowledge.context.commands["notes.reindex"]()
    knowledge.context.services["knowledge.provider"].wait_for_notes(5)
    assert second["directory"] == str(beta.resolve())
    assert second["removed"] >= 1
    state = knowledge.bridge.diagnostics()
    assert state["scope"] == str(beta.resolve())
    # The previous workspace must not stay retrievable after the switch.
    assert knowledge.bridge.retrieve("notes", "alphaonlyterm") == []
    assert knowledge.bridge.retrieve("notes", "betaonlyterm")
    rows = knowledge.context.services["knowledge.provider"].notes.list_sources()["sources"]
    assert rows and all("alpha" not in row["path"] for row in rows)


def test_clearing_workspace_removes_note_scope(knowledge):
    folder = _workspace(knowledge.root, "only", "# Only\n\nonlyterm 内容。")
    knowledge.space.directory = str(folder)
    knowledge.context.commands["notes.reindex"]()
    knowledge.context.services["knowledge.provider"].wait_for_notes(5)
    knowledge.bridge.retrieve_diagnostic("notes", "onlyterm")
    assert knowledge.bridge.retrieve("notes", "onlyterm")
    knowledge.space.directory = None
    result = knowledge.context.commands["notes.reindex"]()
    assert result["removed"] >= 1
    assert knowledge.bridge.retrieve("notes", "onlyterm") == []
    assert knowledge.bridge.retrieve_diagnostic("notes", "onlyterm")["code"] == "knowledge_scope_unavailable"


def test_error_classification_separates_scope_empty_no_match_and_pending(knowledge, monkeypatch):
    service = knowledge.context.services["knowledge.provider"]
    # Empty workspace scope.
    knowledge.space.directory = None
    result = knowledge.bridge.retrieve_diagnostic("mixed", "anything")
    assert result["code"] == "knowledge_scope_unavailable"

    # Configured scope with an empty index reports an empty index, not "no match".
    folder = _workspace(knowledge.root, "emptyish", "# Nothing indexed yet\n")
    knowledge.space.directory = str(folder)
    knowledge.context.commands["notes.reindex"]()
    service.wait_for_notes(5)
    service.notes.prune_all_note_sources()
    assert knowledge.bridge.retrieve_diagnostic("mixed", "anything")["code"] == "knowledge_index_empty"

    # Index with content but no lexical match.
    other = _workspace(knowledge.root, "filled", "# Filled\n\nuniqueterm 内容。")
    knowledge.space.directory = str(other)
    knowledge.context.commands["notes.reindex"]()
    knowledge.context.services["knowledge.provider"].wait_for_notes(5)
    assert knowledge.bridge.retrieve_diagnostic("mixed", "zzzzz")["code"] == "knowledge_no_match"

    # Pending note work is reported as in progress, never as no-match.
    service._note_pending["synthetic"] = {"kind": "file", "path": str(other), "title": "x"}
    monkeypatch.setattr(service, "wait_for_notes", lambda timeout=0: False)
    assert knowledge.bridge.retrieve_diagnostic("mixed", "zzzzz")["code"] == "knowledge_index_in_progress"
    service._note_pending.clear()


def test_failed_index_job_is_reported_as_index_failure(knowledge):
    service = knowledge.context.services["knowledge.provider"]
    folder = _workspace(knowledge.root, "broken", "# Broken\n")
    knowledge.space.directory = str(folder)
    service.notes.prune_all_note_sources()
    service._jobs["job-1"] = {"jobId": "job-1", "kind": "knowledge", "state": "failed",
                              "phase": "failed", "error": "disk read failure"}
    result = knowledge.bridge.retrieve_diagnostic("mixed", "anything")
    assert result["code"] == "knowledge_index_failed"


def test_corrupt_database_is_reported_as_database_error(knowledge, monkeypatch):
    service = knowledge.context.services["knowledge.provider"]

    def broken(*args, **kwargs):
        import sqlite3
        raise sqlite3.DatabaseError("database disk image is malformed")

    monkeypatch.setattr(service.notes, "search", broken)
    result = knowledge.bridge.retrieve_diagnostic("notes", "anything")
    assert result["code"] == "knowledge_database_error"
    assert result["ok"] is False


def test_retrieved_citations_bind_to_real_evidence_and_facts_need_them(knowledge):
    from weavien.ofes import InvocationContext
    from weavien.ofes.real_capabilities import real_knowledge_element, real_ai_analysis_element

    folder = _workspace(
        knowledge.root, "evidence",
        "# 证据\n\n授权关系必须经过显式授权，并记录来源。\n\n第二条证据提到关闭连接必须释放资源。")
    knowledge.space.directory = str(folder)
    knowledge.context.commands["notes.reindex"]()
    knowledge.context.services["knowledge.provider"].wait_for_notes(5)

    class EvidenceAI:
        """Test double: returns one cited fact plus one uncited invented fact."""

        is_mock = True
        provider = SimpleNamespace(id="test-double")

        def status(self):
            return {"health": {"ok": True, "state": "ready"}, "provider": "test-double"}

        def chat(self, messages):
            evidence = []
            for message in messages:
                content = str(message.get("content") or "").strip()
                if content.startswith("{"):
                    import json
                    payload = json.loads(content)
                    evidence = payload.get("sources") or []
            citation = evidence[0]["citationId"] if evidence else "K1"
            return {"ok": True, "text": '{"facts":[{"statement":"授权关系需显式授权","citations":["'
                                         + citation + '"]},{"statement":"完全无来源的编造事实","citations":[]}],'
                                         '"inferences":["推断"],"uncertainties":[],"conflicts":[],"risks":[],'
                                         '"relationships":[],"open_questions":[]}'}

    knowledge_element = real_knowledge_element(knowledge.bridge)
    permissions = InvocationContext(permissions=frozenset({"knowledge.read"}))
    research = knowledge_element.invoke(
        "knowledge.search", {"topic": "授权关系"}, permissions)["research"]
    assert research["sources"]
    first = research["sources"][0]
    assert first["citationId"].startswith(("N", "K"))
    assert first["path"] and first["snippet"]

    analysis_element = real_ai_analysis_element(EvidenceAI())
    analysis = analysis_element.invoke(
        "analysis.run", {"research": research}, permissions)["analysis"]
    assert analysis["facts"] and analysis["facts"][0]["citations"]
    valid = {item["citationId"] for item in research["sources"]}
    assert all(set(fact["citations"]) <= valid for fact in analysis["facts"])
    assert any(item.get("reason") == "model_fact_without_valid_source"
               for item in analysis["inferences"])
    assert analysis["provider"]["realModelOutput"] is False


def test_knowledge_search_rejects_without_scope(knowledge):
    from weavien.ofes import InvocationContext
    from weavien.ofes.real_capabilities import real_knowledge_element
    knowledge.space.directory = None
    element = real_knowledge_element(knowledge.bridge)
    permissions = InvocationContext(permissions=frozenset({"knowledge.read"}))
    with pytest.raises(RuntimeError, match="knowledge_scope_unavailable"):
        element.invoke("knowledge.search", {"topic": "anything"}, permissions)