"""Standalone lifecycle and query contract for the real Weavien knowledge unit.

The unit borrows an already-authorized :class:`RagBridge`.  It never owns the
bridge's service, indexes, workspace, or source files, so stopping the unit is
strictly local and cannot stop shared infrastructure.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from threading import Event, RLock
from typing import Any, Mapping

from .contracts import ElementManifest, OperationContract, ResourceRequirement


_LIFECYCLES = frozenset({"created", "active", "paused", "stopped"})
_HEALTH_STATES = frozenset({"healthy", "degraded", "unavailable"})
_EXECUTION_STATES = frozenset({"completed", "failed", "cancelled"})
_RESULT_STATES = frozenset({"matched", "no_match", "indexing", "partial", "unavailable"})
_MODES = frozenset({"notes", "knowledge", "mixed"})


class KnowledgeUnit:
    """Independently runnable, read-only Knowledge capability.

    ``authorized_sources`` is an optional narrowing policy on top of the
    sources already authorized by the Workspace and Knowledge Base.  Omitting
    it trusts that existing product boundary; supplying it can only reduce the
    visible set and can never add a path to either index.
    """

    manifest = ElementManifest(
        "unit.knowledge", "2.0.0", "Knowledge",
        (OperationContract(
            "knowledge.query", {"request": "object"}, {"response": "object"},
            permissions=("knowledge.read",), side_effects=False,
        ),),
        capabilities=("knowledge.retrieve", "source.trace", "standalone.execute"),
        permissions=("knowledge.read",),
        resources=(ResourceRequirement(
            "weavien.rag-knowledge", "shared-local-index", True,
            "Borrowed RagBridge/RagService; lifecycle remains provider-owned",
        ),),
        ownership="knowledge-unit",
        dependencies=(),
        state_contract={
            "lifecycle": "created|active|paused|stopped",
            "health": "healthy|degraded|unavailable",
        },
        concurrency="shared",
    )

    def __init__(self, rag_bridge, *, authorized_sources: Mapping[str, Any] | None = None):
        self._bridge = rag_bridge
        self._authorization = self._normalize_scope(authorized_sources, allow_empty=True)
        self._lifecycle = "created"
        self._health = "healthy" if bool(getattr(rag_bridge, "available", False)) else "unavailable"
        self._last_error = ""
        self._execution_count = 0
        self._lock = RLock()

    @property
    def state(self) -> dict[str, Any]:
        with self._lock:
            available = bool(getattr(self._bridge, "available", False))
            health = self._health
            if not available:
                health = "unavailable"
            return {
                "lifecycle": self._lifecycle,
                "health": health,
                "accepting": self._lifecycle == "active",
                "execution_count": self._execution_count,
                "last_error": self._last_error,
                "provider_available": available,
                "owns_provider": False,
            }

    def start(self) -> dict[str, Any]:
        """Start or restart this unit without starting shared infrastructure."""
        with self._lock:
            if self._lifecycle == "active":
                return self.state
            if self._lifecycle == "paused":
                raise RuntimeError("knowledge_unit_resume_required")
            self._lifecycle = "active"
            self._health = ("healthy" if bool(getattr(self._bridge, "available", False))
                            else "unavailable")
            self._last_error = ""
            return self.state

    def pause(self) -> dict[str, Any]:
        with self._lock:
            if self._lifecycle != "active":
                raise RuntimeError(f"knowledge_unit_cannot_pause:{self._lifecycle}")
            self._lifecycle = "paused"
            return self.state

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if self._lifecycle != "paused":
                raise RuntimeError(f"knowledge_unit_cannot_resume:{self._lifecycle}")
            self._lifecycle = "active"
            self._health = ("healthy" if bool(getattr(self._bridge, "available", False))
                            else "unavailable")
            return self.state

    def stop(self) -> dict[str, Any]:
        """Stop accepting work.  Deliberately does not unbind/close RagService."""
        with self._lock:
            self._lifecycle = "stopped"
            return self.state

    def execute(self, query: str, source_scope: Mapping[str, Any] | None = None,
                retrieval_params: Mapping[str, Any] | None = None, *,
                cancel_event: Event | None = None) -> dict[str, Any]:
        with self._lock:
            lifecycle = self._lifecycle
        normalized_query = str(query or "").strip()
        if lifecycle != "active":
            return self._result(
                "failed", "unavailable", normalized_query, [], [],
                {"code": "knowledge_unit_not_active", "lifecycle": lifecycle},
                health=self.state["health"],
            )
        if not normalized_query:
            return self._failure(normalized_query, "knowledge_query_required", health="healthy")
        if cancel_event is not None and cancel_event.is_set():
            return self._result("cancelled", "unavailable", normalized_query, [], [],
                                {"code": "knowledge_query_cancelled"}, health=self.state["health"])

        try:
            scope = self._effective_scope(source_scope)
            params = self._normalize_params(retrieval_params)
        except (TypeError, ValueError, PermissionError) as exc:
            return self._failure(normalized_query, str(exc), health="healthy")

        if not bool(getattr(self._bridge, "available", False)):
            return self._failure(normalized_query, "knowledge_provider_unavailable",
                                 health="unavailable")
        diagnostic_fn = getattr(self._bridge, "retrieve_diagnostic", None)
        try:
            if callable(diagnostic_fn):
                diagnostic = diagnostic_fn(
                    scope["mode"], normalized_query, limit=params["limit"],
                    exclude_document_id=params.get("exclude_document_id"),
                )
            else:
                citations = self._bridge.retrieve(
                    scope["mode"], normalized_query, limit=params["limit"],
                    exclude_document_id=params.get("exclude_document_id"),
                )
                diagnostic = {"ok": True, "code": "ready" if citations else "knowledge_no_match",
                              "citations": citations, "state": {}}
        except Exception as exc:  # Provider failures are explicit unit results.
            return self._failure(
                normalized_query, "knowledge_retrieval_failed", detail=str(exc), health="degraded")

        if cancel_event is not None and cancel_event.is_set():
            return self._result("cancelled", "unavailable", normalized_query, [], [],
                                {"code": "knowledge_query_cancelled"}, health=self.state["health"])

        code = str(diagnostic.get("code") or "knowledge_retrieval_failed")
        retrieval_state = diagnostic.get("state") if isinstance(diagnostic.get("state"), Mapping) else {}
        base_diagnostics = {
            "code": code,
            "detail": str(diagnostic.get("detail") or ""),
            "retrieval_state": dict(retrieval_state),
            "mode": scope["mode"],
            "limit": params["limit"],
            "authorization": self._public_scope(scope),
        }
        if not diagnostic.get("ok", False):
            health = ("unavailable" if code in {
                "knowledge_provider_unavailable", "knowledge_database_error"
            } else "degraded")
            return self._failure(normalized_query, code, detail=base_diagnostics["detail"],
                                 diagnostics=base_diagnostics, health=health)
        if code == "knowledge_index_in_progress":
            return self._success(normalized_query, "indexing", [], base_diagnostics, health="healthy")
        if code == "knowledge_no_match":
            return self._success(normalized_query, "no_match", [], base_diagnostics, health="healthy")
        if code != "ready":
            # Empty/unconfigured/index-failed stores are source availability
            # results, not a fabricated match and not an exception.
            health = "degraded" if code in {
                "knowledge_scope_unavailable", "knowledge_index_failed"
            } else "healthy"
            result_status = "no_match" if code == "knowledge_index_empty" else "unavailable"
            return self._success(normalized_query, result_status, [], base_diagnostics, health=health)

        accepted, rejected = self._validate_and_authorize(
            list(diagnostic.get("citations") or []), scope)
        base_diagnostics["rejected_citations"] = rejected
        if not accepted:
            status = "partial" if rejected else "no_match"
            return self._success(normalized_query, status, [], base_diagnostics,
                                 health="degraded" if rejected else "healthy")
        status = "partial" if rejected else "matched"
        return self._success(normalized_query, status, accepted, base_diagnostics,
                             health="degraded" if rejected else "healthy")

    def _success(self, query: str, status: str, citations: list[dict[str, Any]],
                 diagnostics: dict[str, Any], *, health: str) -> dict[str, Any]:
        with self._lock:
            self._execution_count += 1
            self._health = health
            self._last_error = ""
        return self._result("completed", status, query, citations, citations,
                            diagnostics, health=health)

    def _failure(self, query: str, code: str, *, detail: str = "",
                 diagnostics: Mapping[str, Any] | None = None,
                 health: str = "degraded") -> dict[str, Any]:
        data = dict(diagnostics or {})
        data.update({"code": code, "detail": detail or str(data.get("detail") or "")})
        with self._lock:
            self._execution_count += 1
            self._health = health
            self._last_error = code + ((":" + detail) if detail else "")
        return self._result("failed", "unavailable", query, [], [], data, health=health)

    @staticmethod
    def _result(execution_status: str, result_status: str, query: str,
                results: list[dict[str, Any]], citations: list[dict[str, Any]],
                diagnostics: Mapping[str, Any], *, health: str) -> dict[str, Any]:
        if execution_status not in _EXECUTION_STATES or result_status not in _RESULT_STATES:
            raise ValueError("invalid_knowledge_result_state")
        if health not in _HEALTH_STATES:
            raise ValueError("invalid_knowledge_health_state")
        counts = Counter(str(item.get("sourceKind") or "unknown") for item in citations)
        return {
            "execution_status": execution_status,
            "result_status": result_status,
            "health_status": health,
            "query": query,
            "results": list(results),
            "citations": list(citations),
            "source_summary": {
                "result_count": len(results),
                "citation_count": len(citations),
                "by_kind": dict(counts),
            },
            "diagnostics": dict(diagnostics),
        }

    @staticmethod
    def _normalize_params(params: Mapping[str, Any] | None) -> dict[str, Any]:
        if params is None:
            return {"limit": 8, "exclude_document_id": None}
        if not isinstance(params, Mapping):
            raise TypeError("retrieval_params_must_be_object")
        allowed = {"limit", "exclude_document_id"}
        if set(params) - allowed:
            raise ValueError("unsupported_retrieval_parameter")
        limit = int(params.get("limit", 8))
        if not 1 <= limit <= 20:
            raise ValueError("retrieval_limit_out_of_range")
        excluded = params.get("exclude_document_id")
        return {"limit": limit, "exclude_document_id": None if excluded is None else str(excluded)}

    @staticmethod
    def _normalize_scope(scope: Mapping[str, Any] | None, *, allow_empty: bool) -> dict[str, Any]:
        if scope is None:
            return {"mode": "mixed", "source_ids": frozenset(), "paths": tuple()}
        if not isinstance(scope, Mapping):
            raise TypeError("source_scope_must_be_object")
        allowed = {"mode", "source_ids", "paths"}
        if set(scope) - allowed:
            raise ValueError("unsupported_source_scope")
        mode = str(scope.get("mode") or "mixed").strip().lower()
        if mode not in _MODES:
            raise ValueError("invalid_retrieval_mode")
        ids = frozenset(str(item).strip() for item in (scope.get("source_ids") or []) if str(item).strip())
        paths = tuple(Path(str(item)).expanduser().resolve() for item in (scope.get("paths") or []))
        if not allow_empty and not (ids or paths):
            raise ValueError("empty_source_scope")
        return {"mode": mode, "source_ids": ids, "paths": paths}

    def _effective_scope(self, requested: Mapping[str, Any] | None) -> dict[str, Any]:
        scope = self._normalize_scope(requested, allow_empty=True)
        policy = self._authorization
        if policy["mode"] != "mixed" and scope["mode"] not in {policy["mode"], "mixed"}:
            raise PermissionError("knowledge_source_scope_not_authorized")
        if scope["mode"] == "mixed" and policy["mode"] != "mixed":
            scope["mode"] = policy["mode"]
        if policy["source_ids"]:
            requested_ids = scope["source_ids"] or policy["source_ids"]
            if not requested_ids <= policy["source_ids"]:
                raise PermissionError("knowledge_source_scope_not_authorized")
            scope["source_ids"] = requested_ids
        if policy["paths"]:
            requested_paths = scope["paths"] or policy["paths"]
            if any(not self._path_allowed(path, policy["paths"]) for path in requested_paths):
                raise PermissionError("knowledge_source_scope_not_authorized")
            scope["paths"] = requested_paths
        return scope

    @staticmethod
    def _path_allowed(path: Path, roots: tuple[Path, ...]) -> bool:
        return any(path == root or root in path.parents for root in roots)

    def _validate_and_authorize(self, citations: list[Any], scope: Mapping[str, Any]):
        accepted: list[dict[str, Any]] = []
        rejected: list[dict[str, str]] = []
        seen: set[str] = set()
        for raw in citations:
            item = dict(raw) if isinstance(raw, Mapping) else {}
            citation_id = str(item.get("citationId") or "").strip()
            source_id = str(item.get("sourceId") or item.get("documentId") or "").strip()
            snippet = str(item.get("snippet") or "").strip()
            path_text = str(item.get("path") or "").strip()
            reason = ""
            if not citation_id or citation_id in seen or not source_id or not snippet:
                reason = "invalid_citation"
            elif scope["source_ids"] and source_id not in scope["source_ids"]:
                reason = "source_not_authorized"
            elif scope["paths"]:
                if not path_text:
                    reason = "source_not_authorized"
                else:
                    candidate = Path(path_text).expanduser().resolve()
                    if not self._path_allowed(candidate, scope["paths"]):
                        reason = "source_not_authorized"
            if reason:
                rejected.append({"citation_id": citation_id, "reason": reason})
                continue
            seen.add(citation_id)
            accepted.append(item)
        return accepted, rejected

    @staticmethod
    def _public_scope(scope: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "mode": scope["mode"],
            "source_ids": sorted(scope["source_ids"]),
            "paths": [str(path) for path in scope["paths"]],
        }


def _cli_failure(query: str, code: str, bootstrap: Mapping[str, Any], *, detail: str = "") -> dict[str, Any]:
    return {
        "execution_status": "failed",
        "result_status": "unavailable",
        "health_status": "unavailable",
        "query": str(query or "").strip(),
        "results": [],
        "citations": [],
        "source_summary": {"result_count": 0, "citation_count": 0, "by_kind": {}},
        "diagnostics": {"code": code, "detail": detail},
        "bootstrap": dict(bootstrap),
    }


def main(argv: list[str] | None = None) -> int:
    """Special-purpose standalone CLI; the normal app entry remains ``py app.py``."""
    parser = argparse.ArgumentParser(description="Run the Weavien Knowledge Unit without OFES composition")
    parser.add_argument("query", help="Natural-language retrieval query")
    parser.add_argument("--mode", choices=sorted(_MODES), default="mixed")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--workspace", help="Use this existing directory instead of the saved Workspace")
    parser.add_argument("--knowledge-db", help="Override the application knowledge database")
    parser.add_argument("--notes-db", help="Override the application note-index database")
    parser.add_argument("--index-timeout", type=float, default=60.0,
                        help="Seconds to wait for Workspace note indexing (default: 60)")
    args = parser.parse_args(argv)

    # The CLI bootstraps the same host/provider/index path as the application,
    # but does not build PluginRuntime, an OFES composition, or any AI unit.
    from hosts.application_paths import application_paths
    from runtime import HostRuntime
    from runtime.note_space import NoteSpaceProvider
    from services.knowledge import RagBridge, RagService
    from services.knowledge.source_registry import KnowledgeSourceRegistry
    from weavien.product_plugins.rag_knowledge import sync_notes

    project_root = Path(__file__).resolve().parents[2]
    _resource_root, user_data = application_paths(project_root)
    knowledge_db = Path(args.knowledge_db).expanduser().resolve() if args.knowledge_db else (
        user_data / "knowledge" / "knowledge.sqlite3").resolve()
    notes_db = Path(args.notes_db).expanduser().resolve() if args.notes_db else (
        user_data / "knowledge" / "notes-index.sqlite3").resolve()
    registry_path = knowledge_db.parent / "source-registry.json"
    bootstrap: dict[str, Any] = {
        "workspace": "",
        "knowledgeSourceCount": 0,
        "noteSourceCount": 0,
        "pending": 0,
        "knowledgeDatabase": str(knowledge_db),
        "notesDatabase": str(notes_db),
        "sourceRegistry": str(registry_path.resolve()),
    }

    explicit_workspace = None
    if args.workspace:
        explicit_workspace = Path(args.workspace).expanduser().resolve()
        if not explicit_workspace.is_dir():
            response = _cli_failure(args.query, "workspace_not_found", bootstrap,
                                    detail=str(explicit_workspace))
            print(json.dumps(response, ensure_ascii=False, indent=2))
            return 2

    host = HostRuntime(user_data)
    note_space = NoteSpaceProvider(host, directory=explicit_workspace)
    workspace = note_space.configured_directory()
    if not workspace:
        response = _cli_failure(args.query, "workspace_not_configured", bootstrap)
        print(json.dumps(response, ensure_ascii=False, indent=2))
        host.ai.shutdown()
        return 2
    bootstrap["workspace"] = workspace

    service = RagService(knowledge_db, notes_db)
    bridge = RagBridge()
    bridge.bind(service)
    source_registry = KnowledgeSourceRegistry(registry_path)
    bridge.bind_workspace(
        note_space, lambda: sync_notes(service, note_space, source_registry))
    authorization = {"mode": args.mode, "paths": [workspace]} if explicit_workspace else None
    unit = KnowledgeUnit(bridge, authorized_sources=authorization)
    try:
        refresh = bridge.refresh_workspace()
        if not refresh.get("ok", False):
            response = _cli_failure(args.query, "workspace_sync_failed", bootstrap,
                                    detail=str(refresh.get("detail") or refresh.get("error") or ""))
            print(json.dumps(response, ensure_ascii=False, indent=2))
            return 2
        if not service.wait_for_notes(timeout=max(0.0, args.index_timeout)):
            state = bridge.diagnostics()
            bootstrap.update({
                "knowledgeSourceCount": int(state.get("knowledgeSourceCount", 0)),
                "noteSourceCount": int(state.get("noteSourceCount", 0)),
                "pending": int(state.get("pending", 0)),
            })
            response = _cli_failure(args.query, "workspace_index_timeout", bootstrap)
            print(json.dumps(response, ensure_ascii=False, indent=2))
            return 2
        state = bridge.diagnostics()
        registered = source_registry.list_sources()
        bootstrap.update({
            "knowledgeSourceCount": int(state.get("knowledgeSourceCount", 0)),
            "noteSourceCount": int(state.get("noteSourceCount", 0)),
            "pending": int(state.get("pending", 0)),
            "registeredSourceCount": int(registered.get("count", 0)),
        })
        unit.start()
        response = unit.execute(args.query, {"mode": args.mode}, {"limit": args.limit})
        response["bootstrap"] = bootstrap
        print(json.dumps(response, ensure_ascii=False, indent=2))
        return 0 if response["execution_status"] == "completed" else 2
    finally:
        unit.stop()
        bridge.unbind_workspace()
        bridge.unbind(service)
        service.close()
        host.ai.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
