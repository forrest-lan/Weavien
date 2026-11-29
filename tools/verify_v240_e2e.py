"""Repeatable end-to-end verification for the 2.4.0 unified workbench.

Modes
-----
rag          Real RagService/SQLite/FTS retrieval through the shared RagBridge,
             with real citations and honest no-match behaviour. No model needed.
full         Real configured AIService (llama.cpp or provider). Requires an
             actually available model; exits 2 with an explicit reason otherwise.
full-test-double
             Same real RAG + real FileSystemService save, but an explicitly
             labelled deterministic test double instead of a model. Never
             reported as real model output.

Every mode prints one JSON object. Nothing is fabricated: realModelOutput is
only true when the configured provider produced the text.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.knowledge import RagBridge, RagService          # noqa: E402
from weavien.ofes import InvocationContext                    # noqa: E402
from weavien.ofes.real_capabilities import (                  # noqa: E402
    build_real_workbench, real_ai_analysis_element, real_knowledge_element,
)

EVIDENCE = (
    "# OFES 资源生命周期\n\n"
    "授权关系必须经过显式授权；关闭连接时必须释放该关系持有的全部资源租约。\n\n"
    "## 证据二\n\n"
    "资源释放失败时不得报告成功，必须保留资源占用并进入可审计的重试队列。\n\n"
    "## 证据三\n\n"
    "知识库负责参考资料来源管理；检索会返回带 citation 的片段。\n"
)


def _index_workspace(workspace: Path, rag: RagService) -> Path:
    note = workspace / "生命周期证据.md"
    note.write_text(EVIDENCE, encoding="utf-8")
    rag.notes.index_note_file(str(note), note.stem, EVIDENCE)
    return note


def _retrieve(bridge: RagBridge, query: str) -> tuple[dict, list[dict]]:
    element = real_knowledge_element(bridge)
    context = InvocationContext(permissions=frozenset({"knowledge.read"}))
    research = element.invoke("knowledge.search", {"topic": query}, context)["research"]
    return research, research.get("sources") or []


def _validate_citations(sources: list[dict]) -> dict:
    ids = [item.get("citationId") for item in sources]
    return {
        "sources": len(sources),
        "citationIds": ids,
        "allHaveId": all(bool(item.get("citationId")) for item in sources) and bool(sources),
        "allHaveSnippet": all(bool(item.get("snippet")) for item in sources),
        "allHavePathOrTitle": all(bool(item.get("path") or item.get("title")) for item in sources),
        "stableUniqueIds": len(ids) == len(set(ids)),
    }


class TestDoubleAI:
    """Deterministic stand-in. Explicitly NOT a real model."""

    is_mock = True
    provider = type("Provider", (), {"id": "deterministic-test-double"})()

    def status(self):
        return {"health": {"ok": True, "state": "ready"},
                "provider": "deterministic-test-double", "mock": True}

    def chat(self, messages):
        evidence = []
        for message in messages:
            content = str(message.get("content") or "").strip()
            if content.startswith("{"):
                try:
                    payload = json.loads(content)
                except json.JSONDecodeError:
                    continue
                if isinstance(payload.get("sources"), list):
                    evidence = payload["sources"]
        citation = (evidence[0].get("citationId") if evidence else "K1")
        return {"ok": True, "text": json.dumps({
            "facts": [{"statement": "授权关系必须经过显式授权", "citations": [citation]}],
            "inferences": [{"statement": "释放失败时重试是必要的", "citations": [citation]}],
            "uncertainties": [], "conflicts": [], "risks": [], "relationships": [],
            "open_questions": [],
        }, ensure_ascii=False)}


def run_rag(workspace: Path) -> dict:
    rag = RagService(workspace / "knowledge.sqlite3", workspace / "notes.sqlite3")
    try:
        note = _index_workspace(workspace, rag)
        rag.wait_for_notes(10)
        bridge = RagBridge()
        bridge.bind(rag)
        diagnostic = bridge.retrieve_diagnostic("mixed", "资源释放 授权")
        research, sources = _retrieve(bridge, "资源释放 授权") if diagnostic["code"] == "ready" else ({}, [])
        citations = _validate_citations(sources)
        # Compound topic: the concepts appear separately in the source. This is
        # the exact case that previously always failed with knowledge_no_match.
        compound = bridge.retrieve_diagnostic("mixed", "知识库检索")
        no_match = bridge.retrieve_diagnostic("mixed", "zzzz-no-such-topic-zzzz")
        result = {
            "ok": (diagnostic["code"] == "ready" and citations["allHaveId"]
                   and citations["allHaveSnippet"] and citations["stableUniqueIds"]
                   and compound["code"] == "ready"),
            "mode": "rag",
            "workspace": str(workspace),
            "indexedSource": str(note),
            "retrievalCode": diagnostic["code"],
            "citationValidation": citations,
            "compoundQueryCode": compound["code"],
            "compoundSources": len(compound.get("citations") or []),
            "noMatchCode": no_match["code"],
            "realModelOutput": False,
            "modelInvoked": False,
        }
        return result
    finally:
        rag.close()


def run_workbench(workspace: Path, ai_service, *, label: str) -> dict:
    rag = RagService(workspace / "knowledge.sqlite3", workspace / "notes.sqlite3")
    try:
        _index_workspace(workspace, rag)
        rag.wait_for_notes(10)
        bridge = RagBridge()
        bridge.bind(rag)
        from runtime.files import FileSystemService
        workbench = build_real_workbench(
            bridge, ai_service, FileSystemService(), workspace_root=str(workspace))
        execution = workbench.action("execute", {"topic": "资源释放失败时必须重试"})
        if execution.get("error"):
            return {"ok": False, "mode": label, "workspace": str(workspace),
                    "reason": "composition_failed", "detail": execution.get("error"),
                    "realModelOutput": False}
        outputs = (execution.get("execution") or {}).get("outputs") or {}
        analysis = (outputs.get("unit.analysis") or {}).get("analysis") or {}
        provider = analysis.get("provider") or {}
        facts = analysis.get("facts") or []
        valid_ids = {item.get("citationId") for item in analysis.get("sources") or []}
        facts_ok = bool(facts) and all(
            fact.get("citations") and set(fact["citations"]) <= valid_ids for fact in facts)
        preview = workbench.action("preview_save", {"path": "verified-report.md"})
        preview_wrote_file = (workspace / "verified-report.md").exists()
        save = workbench.action("save_document", {
            "path": "verified-report.md", "confirmed": True, "overwrite": False})
        target = workspace / "verified-report.md"
        written = bool(save.get("error") is None and target.is_file()
                       and target.read_text(encoding="utf-8").strip())
        return {
            "ok": facts_ok and written and bool(analysis.get("sources")),
            "mode": label,
            "workspace": str(workspace),
            "sources": len(analysis.get("sources") or []),
            "citationIds": [item.get("citationId") for item in analysis.get("sources") or []],
            "factsWithValidCitations": facts_ok,
            "factCount": len(facts),
            "previewWroteFile": preview_wrote_file,
            "previewSavedFalse": (preview.get("save") or {}).get("saved") is False,
            "saved": save.get("save", {}).get("saved") is True and written,
            "savedPath": str(target) if written else "",
            "realModelOutput": provider.get("realModelOutput") is True,
            "structuredValidated": provider.get("structuredValidated") is True,
            "recoveryApplied": provider.get("recoveryApplied") is True,
            "provider": provider.get("id") or "",
            "mockProvider": provider.get("mock") is True,
            "rawResponseChars": len(str(analysis.get("rawResponse") or "")),
        }
    finally:
        rag.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("rag", "full", "full-test-double"), default="rag")
    parser.add_argument("--workspace", type=Path, default=None,
                        help="existing directory; default is a temporary directory")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--temp-root", type=Path, default=None,
                        help="parent for the temporary workspace (default: ./_tmp_runs)")
    args = parser.parse_args()

    temporary = None
    if args.workspace is not None:
        workspace = args.workspace.expanduser().resolve()
        workspace.mkdir(parents=True, exist_ok=True)
    else:
        # Keep the temporary workspace inside the checkout: predictable ACLs on
        # Windows and clearly excluded from the source package.
        base = (args.temp_root or (Path.cwd() / "_tmp_runs")).expanduser().resolve()
        base.mkdir(parents=True, exist_ok=True)
        workspace = base / f"e2e-{uuid.uuid4().hex[:10]}"
        workspace.mkdir()
        temporary = workspace
    try:
        if args.mode == "rag":
            report = run_rag(workspace)
        elif args.mode == "full-test-double":
            report = run_workbench(workspace, TestDoubleAI(), label="full-test-double")
        else:
            from runtime.host import HostRuntime
            host = HostRuntime(workspace / "user-data")
            try:
                health = (host.ai.status() or {}).get("health") or {}
                if health.get("ok") is not True:
                    report = {
                        "ok": False, "mode": "full", "workspace": str(workspace),
                        "reason": "ai_provider_unavailable",
                        "provider": (host.ai.status() or {}).get("provider"),
                        "realModelOutput": False,
                        "note": "No real model is configured/available in this environment; "
                                "this run is not a real-model verification.",
                    }
                    print(json.dumps(report, ensure_ascii=False, indent=2))
                    return 2
                report = run_workbench(workspace, host.ai, label="full")
            finally:
                host.ai.shutdown()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report.get("ok") else 1
    finally:
        if temporary is not None and not args.keep:
            shutil.rmtree(temporary, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())