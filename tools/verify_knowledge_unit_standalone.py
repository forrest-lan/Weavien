"""Real standalone acceptance for KnowledgeUnit, without OFES composition.

This script creates temporary SQLite/FTS indexes and real source files.  It
does not start app.py, an OFES workbench, AI Analysis, or Knowledge Summary.
It exits non-zero if any of the ten acceptance checks fails.
"""
from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from services.knowledge import RagBridge, RagService
from weavien.ofes.composition import Composition
from weavien.ofes.composition_engine import CompositionEngine
from weavien.ofes.coordinator import OFESCoordinator, RelationSpec
from weavien.ofes.knowledge_unit import KnowledgeUnit


QUERY_ZH = "weavien是什么"
QUERY_MIXED = "Weavien Markdown 工作台是什么"
QUERY_MISSING = "完全不存在的虚构主题XYZ987"
FORBIDDEN_RUNTIME_MODULE = "weavien.ofes.real_capabilities"


def _forbidden_constructor(name: str, attempts: list[str]):
    def reject(*_args, **_kwargs):
        attempts.append(name)
        raise AssertionError(f"forbidden_component_created:{name}")
    return reject


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _run_case(records: list[dict[str, Any]], number: int, name: str,
              operation: Callable[[], dict[str, Any] | None]) -> None:
    try:
        detail = operation() or {}
        records.append({"number": number, "name": name, "status": "passed", "detail": detail})
    except Exception as exc:  # Each failure remains visible in the JSON report.
        records.append({
            "number": number, "name": name, "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
        })


def verify() -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    forbidden_attempts: list[str] = []
    real_results: dict[str, dict[str, Any]] = {}

    with tempfile.TemporaryDirectory(prefix="weavien-ku-standalone-") as temporary:
        temp_root = Path(temporary).resolve()
        authorized = temp_root / "authorized"
        unauthorized = temp_root / "unauthorized"
        authorized.mkdir()
        unauthorized.mkdir()
        source = authorized / "weavien.md"
        source_text = (
            "# Weavien\n\n"
            "Weavien 是一个 Markdown-first 个人工作台，整合资料管理、本地 AI 和智能工作辅助。\n\n"
            "它以 Markdown 写作为中心，并通过本地知识检索返回可追溯的真实引用。\n"
        )
        source.write_text(source_text, encoding="utf-8")
        note = authorized / "workspace-note.md"
        note_text = "# Workspace Note\n\nWeavien Markdown 工作台支持中文与 English mixed query。\n"
        note.write_text(note_text, encoding="utf-8")

        service = RagService(temp_root / "knowledge.sqlite3", temp_root / "notes.sqlite3")
        bridge = RagBridge()
        bridge.bind(service)
        unit = KnowledgeUnit(bridge, authorized_sources={"mode": "mixed", "paths": [authorized]})

        # If the standalone path accidentally tries to construct any OFES
        # collaboration primitive, fail immediately and record the attempt.
        with ExitStack() as guards:
            for name, cls in (
                ("OFESCoordinator", OFESCoordinator),
                ("CompositionEngine", CompositionEngine),
                ("RelationSpec", RelationSpec),
                ("Composition", Composition),
            ):
                guards.enter_context(patch.object(
                    cls, "__init__", _forbidden_constructor(name, forbidden_attempts)))
            try:
                service.import_reference_text(
                    "Weavien", source_text, source_path=str(source), parser_version="acceptance:1")
                service.notes.index_note_file(str(note), "Workspace Note", note_text)

                def independent_start():
                    state = unit.start()
                    _require(state["lifecycle"] == "active", "unit_did_not_start")
                    _require(state["owns_provider"] is False, "unit_claimed_shared_provider")
                    return state

                _run_case(records, 1, "独立启动", independent_start)

                def real_retrieval():
                    result = unit.execute("Markdown-first 个人工作台", {"mode": "knowledge"})
                    real_results["real"] = result
                    _require(result["execution_status"] == "completed", "retrieval_not_completed")
                    _require(result["result_status"] == "matched", "real_document_not_matched")
                    _require(any("Markdown-first" in item["snippet"] for item in result["citations"]),
                             "real_source_fragment_missing")
                    return {"citation_count": len(result["citations"]),
                            "database": str(temp_root / "knowledge.sqlite3")}

                _run_case(records, 2, "真实知识检索", real_retrieval)

                def chinese_query():
                    result = unit.execute(QUERY_ZH)
                    real_results["chinese"] = result
                    _require(result["result_status"] == "matched", "chinese_query_not_matched")
                    _require(result["query"] == QUERY_ZH, "chinese_query_changed")
                    return {"query": result["query"], "citation_count": len(result["citations"])}

                _run_case(records, 3, "中文查询", chinese_query)

                def mixed_query():
                    result = unit.execute(QUERY_MIXED)
                    real_results["mixed"] = result
                    _require(result["result_status"] == "matched", "mixed_query_not_matched")
                    _require(result["source_summary"]["citation_count"] > 0, "mixed_query_has_no_evidence")
                    return {"query": result["query"],
                            "source_kinds": sorted(result["source_summary"]["by_kind"])}

                _run_case(records, 4, "中英文混合查询", mixed_query)

                def normal_no_match():
                    result = unit.execute(QUERY_MISSING)
                    real_results["no_match"] = result
                    _require(result["execution_status"] == "completed", "no_match_not_completed")
                    _require(result["result_status"] == "no_match", "no_match_wrong_result_status")
                    _require(result["health_status"] == "healthy", "no_match_damaged_health")
                    _require(unit.state["health"] == "healthy", "unit_health_not_healthy_after_no_match")
                    return {key: result[key] for key in (
                        "execution_status", "result_status", "health_status", "query")}

                _run_case(records, 5, "正常无匹配", normal_no_match)

                def citation_validation():
                    result = real_results.get("chinese") or unit.execute(QUERY_ZH)
                    _require(bool(result["citations"]), "citation_missing")
                    validated = []
                    for citation in result["citations"]:
                        citation_id = str(citation.get("citationId") or "")
                        source_id = str(citation.get("sourceId") or citation.get("documentId") or "")
                        citation_path = Path(str(citation.get("path") or "")).resolve()
                        snippet = str(citation.get("snippet") or "")
                        _require(bool(citation_id), "citation_id_missing")
                        _require(bool(source_id), "citation_source_identity_missing")
                        _require(citation_path in {source, note}, "citation_path_is_not_real_test_source")
                        _require(citation_path.is_file(), "citation_source_file_missing")
                        original = citation_path.read_text(encoding="utf-8")
                        _require(bool(snippet) and snippet in original, "citation_snippet_not_in_source")
                        validated.append({"citation_id": citation_id, "source_id": source_id,
                                          "path": str(citation_path), "snippet": snippet})
                    return {"validated": validated}

                _run_case(records, 6, "Citation 真实有效性", citation_validation)

                def lifecycle():
                    lifecycle_unit = KnowledgeUnit(
                        bridge, authorized_sources={"mode": "mixed", "paths": [authorized]})
                    transitions = [lifecycle_unit.start()["lifecycle"]]
                    first = lifecycle_unit.execute(QUERY_ZH)
                    _require(first["result_status"] == "matched", "lifecycle_first_execute_failed")
                    transitions.append(lifecycle_unit.pause()["lifecycle"])
                    paused = lifecycle_unit.execute(QUERY_ZH)
                    _require(paused["diagnostics"]["code"] == "knowledge_unit_not_active",
                             "paused_unit_accepted_query")
                    transitions.append(lifecycle_unit.resume()["lifecycle"])
                    second = lifecycle_unit.execute(QUERY_ZH)
                    _require(second["result_status"] == "matched", "lifecycle_resume_execute_failed")
                    transitions.append(lifecycle_unit.stop()["lifecycle"])
                    transitions.append(lifecycle_unit.start()["lifecycle"])
                    third = lifecycle_unit.execute(QUERY_ZH)
                    _require(third["result_status"] == "matched", "lifecycle_restart_execute_failed")
                    _require(transitions == ["active", "paused", "active", "stopped", "active"],
                             "unexpected_lifecycle_transitions")
                    lifecycle_unit.stop()
                    return {"transitions": transitions, "executions": 3}

                _run_case(records, 7, "完整生命周期", lifecycle)

                def shared_service_isolation():
                    unit.stop()
                    _require(bridge.available is True, "bridge_unbound_by_unit_stop")
                    status = service.index_status()
                    _require(status["available"] is True, "service_closed_by_unit_stop")
                    _require(Path(service.knowledge.db_path).is_file(), "knowledge_database_inaccessible")
                    direct = bridge.retrieve_diagnostic("knowledge", QUERY_ZH, limit=2)
                    _require(direct["code"] == "ready" and direct["citations"],
                             "shared_service_cannot_retrieve_after_unit_stop")
                    unit.start()
                    return {"bridge_available": bridge.available,
                            "service_available": status["available"],
                            "database_accessible": True,
                            "direct_citations": len(direct["citations"])}

                _run_case(records, 8, "共享服务隔离", shared_service_isolation)

                def authorization_boundary():
                    denied = unit.execute(
                        QUERY_ZH, {"mode": "mixed", "paths": [unauthorized]})
                    _require(denied["execution_status"] == "failed", "unauthorized_scope_not_rejected")
                    _require(denied["diagnostics"]["code"] == "knowledge_source_scope_not_authorized",
                             "wrong_authorization_diagnostic")
                    narrowed = unit.execute(
                        QUERY_ZH, {"mode": "knowledge", "paths": [source]})
                    _require(narrowed["result_status"] == "matched", "authorized_narrow_scope_failed")
                    _require(all(Path(item["path"]).resolve() == source
                                 for item in narrowed["citations"]),
                             "narrow_scope_returned_other_source")
                    return {"unauthorized_code": denied["diagnostics"]["code"],
                            "narrowed_citations": len(narrowed["citations"])}

                _run_case(records, 9, "授权边界", authorization_boundary)

                def no_composition():
                    _require(forbidden_attempts == [],
                             "forbidden_components_were_constructed:" + ",".join(forbidden_attempts))
                    _require(FORBIDDEN_RUNTIME_MODULE not in sys.modules,
                             "ai_analysis_or_summary_module_was_loaded")
                    _require("app" not in sys.modules, "app_was_started")
                    _require(unit.manifest.dependencies == (), "standalone_manifest_has_dependencies")
                    return {
                        "forbidden_constructor_attempts": list(forbidden_attempts),
                        "real_capabilities_loaded": False,
                        "app_loaded": False,
                        "manifest_dependencies": [],
                    }

                _run_case(records, 10, "完全脱离 OFES 组合", no_composition)
            finally:
                unit.stop()
                bridge.unbind(service)
                service.close()

    passed = sum(item["status"] == "passed" for item in records)
    return {
        "suite": "knowledge_unit_standalone_acceptance",
        "status": "passed" if passed == 10 else "failed",
        "summary": {"passed": passed, "failed": 10 - passed, "total": 10},
        "runtime": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "sqlite": sqlite3.sqlite_version,
            "platform": platform.platform(),
        },
        "uses": ["KnowledgeUnit", "RagBridge", "RagService", "LocalKnowledgeService", "SQLite/FTS"],
        "forbidden_constructor_attempts": forbidden_attempts,
        "tests": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify standalone Knowledge Unit with real SQLite retrieval")
    parser.add_argument("--output", help="Optional UTF-8 JSON report path")
    args = parser.parse_args(argv)
    report = verify()
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
