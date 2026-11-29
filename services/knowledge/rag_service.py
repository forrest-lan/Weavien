"""Background RAG indexing and retrieval for notes and reference knowledge.

The two domains intentionally use separate SQLite stores. Notes are an index of
the author's workspace; knowledge sources are read-only reference material.
"""
from __future__ import annotations

import sqlite3
import threading
import uuid
from pathlib import Path
from time import monotonic
from typing import Any

from services.markdown_standardization import MarkdownStandardizationService

from .local_knowledge import LocalKnowledgeService
from .retrieval_quality import rerank

RETRIEVAL_MODES = frozenset({"off", "notes", "knowledge", "mixed"})
_CITATION_CHARS = 260
_TOTAL_REFERENCE_CHARS = 4800


class RagBridge:
    """Stable host-side handle while the product plugin owns activation."""

    def __init__(self) -> None:
        self._service: RagService | None = None
        self._lock = threading.RLock()
        self._workspace_provider = None
        self._workspace_refresh = None
        self._workspace_refresh_attempted = False

    def bind(self, service: "RagService") -> None:
        with self._lock:
            self._service = service

    def unbind(self, service: "RagService") -> None:
        with self._lock:
            if self._service is service:
                self._service = None

    def bind_workspace(self, provider, refresh) -> None:
        """Bind the product plugin's existing workspace scope and reindex command."""
        with self._lock:
            self._workspace_provider = provider
            self._workspace_refresh = refresh

    def unbind_workspace(self) -> None:
        with self._lock:
            self._workspace_provider = None
            self._workspace_refresh = None
            self._workspace_refresh_attempted = False

    def refresh_workspace(self) -> dict[str, Any]:
        """Queue the active workspace through the existing RAG note index."""
        with self._lock:
            refresh = self._workspace_refresh
        if not callable(refresh):
            return {"ok": False, "error": "knowledge_provider_unavailable"}
        try:
            result = refresh()
            with self._lock:
                self._workspace_refresh_attempted = True
            return result if isinstance(result, dict) else {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": "knowledge_retrieval_failed", "detail": str(exc)}

    def diagnostics(self) -> dict[str, Any]:
        with self._lock:
            service = self._service
            provider = self._workspace_provider
            refresh_attempted = self._workspace_refresh_attempted
        if service is None:
            return {"ok": False, "code": "knowledge_provider_unavailable",
                    "available": False, "scope": ""}
        scope = ""
        if provider is not None:
            try:
                scope = str(provider.configured_directory() or "")
            except Exception:
                scope = ""
        try:
            state = service.index_status()
        except Exception as exc:  # noqa: BLE001 - diagnostics must survive a bad store
            return {"ok": False, "code": "knowledge_database_error", "available": False,
                    "scope": scope, "detail": f"{type(exc).__name__}: {exc}"}
        return {**state, "scope": scope, "refreshAttempted": refresh_attempted}

    def retrieve_diagnostic(self, mode: str, query: str, *, limit: int = 6,
                            exclude_document_id: str | None = None) -> dict[str, Any]:
        """Retrieve from the shared service and preserve the reason for emptiness."""
        with self._lock:
            service = self._service
        if service is None:
            return {"ok": False, "code": "knowledge_provider_unavailable", "citations": []}
        try:
            service.wait_for_notes(timeout=3.0)
            citations = service.retrieve(
                mode, query, limit=limit, exclude_document_id=exclude_document_id)
            state = self.diagnostics()
            if citations:
                return {"ok": True, "code": "ready", "citations": citations, "state": state}
            if not state.get("ok", True) or state.get("code") == "knowledge_database_error":
                code = "knowledge_database_error"
            elif not state.get("storesExist", False):
                code = "knowledge_store_missing"
            elif int(state.get("pending", 0)) > 0:
                code = "knowledge_index_in_progress"
            elif not state.get("initialized", True):
                code = "knowledge_store_uninitialized"
            elif int(state.get("sourceCount", 0)) == 0:
                job = state.get("indexJob") or {}
                if job.get("state") == "failed" or state.get("lastError"):
                    code = "knowledge_index_failed"
                elif not state.get("scope"):
                    code = "knowledge_scope_unavailable"
                else:
                    code = "knowledge_index_empty"
            else:
                code = "knowledge_no_match"
            return {"ok": True, "code": code, "citations": [], "state": state}
        except sqlite3.DatabaseError as exc:
            return {"ok": False, "code": "knowledge_database_error",
                    "citations": [], "detail": str(exc), "state": self.diagnostics()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "code": "knowledge_retrieval_failed",
                    "citations": [], "detail": str(exc), "state": self.diagnostics()}

    def retrieve(self, mode: str, query: str, *, limit: int = 6,
                 exclude_document_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            service = self._service
        if service is None:
            return []
        return service.retrieve(mode, query, limit=limit, exclude_document_id=exclude_document_id)

    def queue_note_file(self, path: str, title: str) -> bool:
        """Refresh one saved workspace note via the existing background index.

        The file is read by the worker, not during the UI save operation.
        """
        with self._lock:
            service = self._service
        if service is None:
            return False
        service.queue_note_file(path, title)
        return True

    def import_reference_text(self, title: str, text: str, *,
                              source_path: str | None = None, parser_version: str = "markitdown:0.1") -> dict[str, Any]:
        with self._lock:
            service = self._service
        if service is None:
            return {"ok": False, "error": "knowledge_index_unavailable"}
        return service.import_reference_text(title, text, source_path=source_path, parser_version=parser_version)

    @property
    def available(self) -> bool:
        with self._lock:
            return self._service is not None


class RagService:
    """Owns the note/reference indexes and the background index queues."""

    def __init__(
        self,
        knowledge_db_path: str | Path,
        notes_db_path: str | Path,
        standardizer: MarkdownStandardizationService | None = None,
    ) -> None:
        standardizer = standardizer or MarkdownStandardizationService()
        self.knowledge = LocalKnowledgeService(
            knowledge_db_path, standardizer, source_kind="reference", collection_id="knowledge"
        )
        self.notes = LocalKnowledgeService(
            notes_db_path, standardizer, source_kind="note", collection_id="notes"
        )
        self._closed = False
        self._jobs: dict[str, dict[str, Any]] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._jobs_lock = threading.RLock()
        self._folder_lock = threading.Lock()
        self._note_pending: dict[str, dict[str, Any]] = {}
        self._note_lock = threading.RLock()
        self._note_idle = threading.Condition(self._note_lock)
        self._note_active = 0
        self._note_index_attempted = False
        self._note_last_error = ""
        self._note_event = threading.Event()
        self._note_thread = threading.Thread(
            target=self._note_worker, name="weavien-note-index", daemon=True
        )
        self._note_thread.start()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        with self._jobs_lock:
            for event in self._cancel_events.values():
                event.set()
        self._note_event.set()
        self._note_thread.join(timeout=2)

    # Reference source indexing -----------------------------------------
    def start_folder_index(self, folder: str | Path, recursive: bool = True) -> dict[str, Any]:
        if self._closed:
            raise RuntimeError("knowledge_index_unavailable")
        job_id = uuid.uuid4().hex
        cancel = threading.Event()
        with self._jobs_lock:
            self._cancel_events[job_id] = cancel
            self._jobs[job_id] = {
                "ok": True, "jobId": job_id, "kind": "knowledge", "state": "queued",
                "phase": "queued", "done": 0, "total": 0, "current": "",
                "result": None, "error": None,
            }
        threading.Thread(
            target=self._run_folder_index, args=(job_id, Path(folder), bool(recursive), cancel),
            name=f"weavien-rag-{job_id[:8]}", daemon=True,
        ).start()
        return {"ok": True, "jobId": job_id, "state": "queued"}

    def _run_folder_index(self, job_id: str, folder: Path, recursive: bool, cancel: threading.Event) -> None:
        with self._folder_lock:
            self._run_folder_index_locked(job_id, folder, recursive, cancel)

    def _run_folder_index_locked(self, job_id: str, folder: Path, recursive: bool,
                                 cancel: threading.Event) -> None:
        self._update_job(job_id, state="running", phase="indexing")

        def progress(done: int, total: int, current: str) -> None:
            self._update_job(job_id, done=done, total=total, current=current)

        try:
            result = self.knowledge.index_folder(
                folder, recursive, progress=progress, cancelled=cancel.is_set
            )
            state = ("cancelled" if result.get("cancelled") else
                     "completed_with_errors" if not result.get("ok", False) else "completed")
            self._update_job(job_id, state=state, phase=state, result=result,
                             done=int(result.get("processed", 0)),
                             total=int(result.get("scanned", 0)), current="")
        except Exception as exc:  # Background failure is data for the panel.
            self._update_job(job_id, state="failed", phase="failed", error=str(exc))

    def job_status(self, job_id: str) -> dict[str, Any]:
        with self._jobs_lock:
            job = self._jobs.get(str(job_id))
            if job is None:
                raise KeyError("knowledge_job_not_found")
            return dict(job)

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._jobs_lock:
            job = self._jobs.get(str(job_id))
            if job is None:
                raise KeyError("knowledge_job_not_found")
            cancel = self._cancel_events.get(str(job_id))
        if cancel is not None:
            cancel.set()
        return {"ok": True, "jobId": str(job_id), "cancelRequested": True}

    def _update_job(self, job_id: str, **values: Any) -> None:
        with self._jobs_lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.update(values)

    # Note indexing ------------------------------------------------------
    def queue_note(self, document_id: str, revision: int, title: str,
                   text: str, path: str | None = None) -> None:
        if self._closed:
            return
        key = str(document_id)
        with self._note_lock:
            self._note_pending[key] = {
                "documentId": key,
                "revision": int(revision),
                "title": str(title or ""),
                "text": str(text or ""),
                "path": path,
            }
        self._note_event.set()

    def queue_note_file(self, path: str, title: str, text: str | None = None) -> None:
        if self._closed:
            return
        key = "file:" + str(path)
        with self._note_lock:
            self._note_pending[key] = {"kind": "file", "path": str(path), "title": str(title or ""), "text": text}
        self._note_event.set()

    def _note_worker(self) -> None:
        while not self._closed:
            self._note_event.wait(timeout=1.0)
            self._note_event.clear()
            while not self._closed:
                with self._note_lock:
                    if not self._note_pending:
                        break
                    document_id, item = next(iter(self._note_pending.items()))
                    self._note_pending.pop(document_id, None)
                    self._note_active += 1
                try:
                    if item.get("kind") == "file":
                        self.notes.index_note_file(item["path"], item["title"], item["text"] if item.get("text") is not None else Path(item["path"]).read_text(encoding="utf-8-sig", errors="replace"))
                    else:
                        self.notes.index_document(
                        item["documentId"], item["revision"], item["title"],
                        item["text"], path=item.get("path"),
                    )
                    self._note_last_error = ""
                except Exception as exc:  # noqa: BLE001 - evidence for diagnostics
                    # The next document event retries with the latest revision.
                    self._note_last_error = f"{type(exc).__name__}: {exc}"
                    continue
                finally:
                    with self._note_idle:
                        self._note_active -= 1
                        self._note_index_attempted = True
                        self._note_idle.notify_all()

    def note_status(self) -> dict[str, Any]:
        with self._note_lock:
            return {"ok": True, "pending": len(self._note_pending) + self._note_active,
                    "active": self._note_active,
                    "initialized": self._note_index_attempted or not self._note_pending,
                    "lastError": self._note_last_error}

    def wait_for_notes(self, timeout: float = 3.0) -> bool:
        deadline = monotonic() + max(0.0, float(timeout))
        with self._note_idle:
            while self._note_pending or self._note_active:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    return False
                self._note_idle.wait(remaining)
            return True

    def index_status(self) -> dict[str, Any]:
        note_sources = self.notes.list_sources().get("sources", [])
        knowledge_sources = self.knowledge.list_sources().get("sources", [])
        note_state = self.note_status()
        with self._jobs_lock:
            jobs = list(self._jobs.values())
        latest = jobs[-1] if jobs else None
        return {
            "ok": True,
            "available": not self._closed,
            "storesExist": self.notes.db_path.is_file() and self.knowledge.db_path.is_file(),
            "initialized": bool(note_state.get("initialized")),
            "pending": int(note_state.get("pending", 0)),
            "noteSourceCount": len(note_sources),
            "knowledgeSourceCount": len(knowledge_sources),
            "sourceCount": len(note_sources) + len(knowledge_sources),
            "chunkCount": sum(int(item.get("chunks", 0)) for item in (*note_sources, *knowledge_sources)),
            "lastError": str(note_state.get("lastError") or ""),
            "indexJob": None if latest is None else {
                "jobId": latest.get("jobId"), "state": latest.get("state"),
                "phase": latest.get("phase"), "error": latest.get("error"),
            },
        }

    def import_reference_text(self, title: str, text: str, *,
                              source_path: str | None = None, parser_version: str = "markitdown:0.1") -> dict[str, Any]:
        if self._closed:
            raise RuntimeError("knowledge_index_unavailable")
        result = self.knowledge.import_text(title, text, source_path=source_path, parser_version=parser_version)
        return {**result, "ok": True, "sourceKind": "reference"}

    # Retrieval ----------------------------------------------------------
    def search_notes(self, query: str, limit: int = 8,
                     exclude_document_id: str | None = None) -> dict[str, Any]:
        result = self.notes.search(query, limit=max(1, min(int(limit), 20)))
        rows = result.get("results", [])
        if exclude_document_id:
            rows = [row for row in rows if str(row.get("documentId") or "") != str(exclude_document_id)]
        citations = self._citations(rows, "note", "N")
        return {"ok": True, "results": rows[:int(limit)], "citations": citations}

    def search_knowledge(self, query: str, limit: int = 8) -> dict[str, Any]:
        # Retrieve a wider lexical pool for the optional local reranker.
        # The source SQLite index remains authoritative and unchanged.
        candidates = self.knowledge.search(query, limit=min(20, max(8, int(limit) * 4)))
        rows = candidates.get("results", [])
        rows, method = rerank(query, rows)
        rows = rows[:max(1, int(limit))]
        citations = self._citations(rows, "knowledge", "K")
        return {"ok": True, "results": rows, "citations": citations, "retrievalMethod": method}

    def retrieve(self, mode: str, query: str, *, limit: int = 6,
                 exclude_document_id: str | None = None) -> list[dict[str, Any]]:
        mode = str(mode or "off").strip().lower()
        if mode not in RETRIEVAL_MODES:
            raise ValueError("invalid_retrieval_mode")
        if mode == "off" or not str(query or "").strip():
            return []
        limit = max(1, min(int(limit), 20))
        citations: list[dict[str, Any]] = []
        if mode in ("notes", "mixed"):
            citations.extend(self.search_notes(
                query, limit=limit, exclude_document_id=exclude_document_id
            ).get("citations", []))
        if mode in ("knowledge", "mixed"):
            citations.extend(self.search_knowledge(query, limit=limit).get("citations", []))
        return self._dedupe(citations)

    @staticmethod
    def _citations(rows: list[dict[str, Any]], source_kind: str, prefix: str) -> list[dict[str, Any]]:
        citations = []
        for index, row in enumerate(rows, 1):
            content = str(row.get("snippet") or row.get("content") or "")
            path = str(row.get("path") or "")
            citations.append({
                "citationId": f"{prefix}{index}",
                "sourceKind": source_kind,
                "sourceId": str(row.get("sourceId") or ""),
                "documentId": row.get("documentId"),
                "revision": row.get("revision"),
                "collectionId": row.get("collectionId"),
                "title": str(row.get("title") or ""),
                "headingPath": str(row.get("heading") or ""),
                "blockType": row.get("blockType"), "charStart": row.get("charStart"), "charEnd": row.get("charEnd"),
                "path": "" if path.startswith("note://") else path,
                "snippet": content[:_CITATION_CHARS],
                "score": float(row.get("rank") or 0.0),
            })
        return citations

    @staticmethod
    def _dedupe(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple[str, str, str]] = set()
        result: list[dict[str, Any]] = []
        total = 0
        for item in citations:
            source_id = str(item.get("documentId") or item.get("sourceId") or "")
            key = (str(item.get("sourceKind") or ""), source_id, str(item.get("snippet") or "")[:96])
            if key in seen:
                continue
            size = len(str(item.get("snippet") or ""))
            if result and total + size > _TOTAL_REFERENCE_CHARS:
                break
            seen.add(key)
            result.append(item)
            total += size
        # Keep citation IDs stable after cross-domain de-duplication.
        counters = {"note": 0, "knowledge": 0}
        for item in result:
            kind = "note" if item.get("sourceKind") == "note" else "knowledge"
            counters[kind] += 1
            item["citationId"] = ("N" if kind == "note" else "K") + str(counters[kind])
        return result
