from __future__ import annotations

import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)


class ExternalFileSyncService:
    """Watch open document paths and coordinate guarded external reloads.

    File I/O and polling stay in Python. The renderer only reports its active
    document's uncommitted state and asks the service to apply a detected
    change, so a CodeMirror journal is never overwritten by a background read.
    """

    def __init__(self, files, documents, emit, *, interval: float = 1.5) -> None:
        self.files = files
        self.documents = documents
        self.emit = emit
        self.interval = max(0.2, float(interval))
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._observed: dict[str, str] = {}
        self._pending: dict[str, dict[str, Any]] = {}
        self._candidates: dict[str, str] = {}
        self._warned: set[str] = set()
        self._active_document_id = ""
        self._active_dirty = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="weavien-file-sync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=max(1.0, self.interval + 0.5))
        self._thread = None

    def update_renderer_state(self, document_id: str, dirty: bool) -> None:
        with self._lock:
            self._active_document_id = str(document_id or "")
            self._active_dirty = bool(dirty)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.scan_once()
            except Exception:  # noqa: BLE001
                logger.exception("external file sync scan failed")
            self._stop_event.wait(self.interval)

    @staticmethod
    def _key(document_id: str, path: str) -> str:
        return f"{document_id}:{path}"

    def _emit(self, name: str, payload: dict[str, Any]) -> None:
        try:
            self.emit(name, payload)
        except Exception:  # noqa: BLE001
            logger.exception("external file sync event failed: %s", name)

    def _is_dirty(self, document: dict[str, Any]) -> bool:
        if bool(document.get("dirty")):
            return True
        with self._lock:
            return bool(self._active_dirty and document.get("documentId") == self._active_document_id)

    def scan_once(self) -> list[dict[str, Any]]:
        """Perform one scan and return detected external changes for tests/logging."""
        listing = self.documents.document_list()
        if not isinstance(listing, dict) or not listing.get("ok"):
            return []
        changes: list[dict[str, Any]] = []
        for document in listing.get("documents", ()):
            if not isinstance(document, dict):
                continue
            document_id = str(document.get("documentId") or "")
            path = str(document.get("path") or "")
            if not document_id or not path:
                continue
            key = self._key(document_id, path)
            signature_result = self.files.file_signature(path)
            if not isinstance(signature_result, dict) or not signature_result.get("ok"):
                continue
            if not signature_result.get("exists"):
                with self._lock:
                    self._observed[key] = str(signature_result.get("signature") or "missing")
                    self._pending.pop(document_id, None)
                    self._candidates.pop(key, None)
                    first = key not in self._warned
                    self._warned.add(key)
                if first:
                    self._emit("file:externalMissing", {"documentId": document_id, "path": path})
                continue
            signature = str(signature_result.get("signature") or "")
            with self._lock:
                previous = self._observed.get(key)
                pending = self._pending.get(document_id)
                candidate = self._candidates.get(key)
            if previous == signature and pending is None:
                with self._lock:
                    self._candidates.pop(key, None)
                continue
            if pending and pending.get("signature") == signature and self._is_dirty(document):
                continue
            # For known files, require two stable scans before reading. This avoids
            # accepting a half-written atomic-replace intermediate state.
            if previous is not None and candidate != signature:
                with self._lock:
                    self._candidates[key] = signature
                continue
            disk = self.files.read_markdown_text(path)
            if not isinstance(disk, dict) or not disk.get("ok") or not isinstance(disk.get("text"), str):
                continue
            verified = self.files.file_signature(path)
            if not isinstance(verified, dict) or not verified.get("exists") or str(verified.get("signature") or "") != signature:
                if isinstance(verified, dict) and verified.get("ok"):
                    with self._lock:
                        self._candidates[key] = str(verified.get("signature") or "")
                continue
            if disk["text"] == document.get("text"):
                with self._lock:
                    self._observed[key] = signature
                    self._pending.pop(document_id, None)
                    self._candidates.pop(key, None)
                    self._warned.discard(key)
                continue
            if self._is_dirty(document):
                with self._lock:
                    self._pending[document_id] = {
                        "documentId": document_id, "path": path, "signature": signature,
                        "text": disk["text"], "revision": int(document.get("revision") or 0),
                    }
                    first = key not in self._warned
                    self._warned.add(key)
                if first:
                    self._emit("file:externalConflict", {"documentId": document_id, "path": path})
                continue
            with self._lock:
                self._pending[document_id] = {
                    "documentId": document_id, "path": path, "signature": signature,
                    "text": disk["text"], "revision": int(document.get("revision") or 0),
                }
                self._warned.discard(key)
            change = {"documentId": document_id, "path": path, "signature": signature}
            changes.append(change)
            self._emit("file:externalChanged", change)
        return changes

    def apply_pending(self, document_id: str) -> dict[str, Any]:
        document_id = str(document_id or "")
        with self._lock:
            pending = dict(self._pending.get(document_id) or {})
        if not pending:
            return {"ok": True, "applied": False}
        listing = self.documents.document_list()
        if not isinstance(listing, dict) or not listing.get("ok"):
            return {"ok": False, "error": "document_list_unavailable"}
        document = next((item for item in listing.get("documents", ())
                         if str(item.get("documentId") or "") == document_id), None)
        if document is None:
            with self._lock:
                self._pending.pop(document_id, None)
            return {"ok": True, "applied": False}
        if self._is_dirty(document):
            self._emit("file:externalConflict", {"documentId": document_id, "path": pending.get("path", "")})
            return {"ok": True, "applied": False, "deferred": True}
        result = self.documents.document_reload_external(
            document_id, str(pending.get("text") or ""), str(pending.get("path") or ""),
            int(pending.get("revision") or 0),
        )
        if not isinstance(result, dict) or not result.get("ok"):
            return result if isinstance(result, dict) else {"ok": False, "error": "external_reload_failed"}
        key = self._key(document_id, str(pending.get("path") or ""))
        with self._lock:
            self._observed[key] = str(pending.get("signature") or "")
            self._pending.pop(document_id, None)
            self._candidates.pop(key, None)
            self._warned.discard(key)
        snapshot = result.get("snapshot") or {}
        self._emit("file:externalReloaded", {"documentId": document_id, "path": pending.get("path", ""), "snapshot": snapshot})
        return {"ok": True, "applied": True, "snapshot": snapshot}


class RuntimeFileSyncMixin:
    def bind_documents(self, documents) -> None:
        """Bind the existing DocumentProtocolAPI and recreate the watcher state."""
        self.stop_file_sync()
        self._documents = documents
        self._external_sync = ExternalFileSyncService(
            self.host.files, documents, self.host.events.emit,
        )

    def start_file_sync(self) -> None:
        if self._external_sync is not None:
            self._external_sync.start()

    def stop_file_sync(self) -> None:
        if self._external_sync is not None:
            self._external_sync.stop()

    def file_sync_state(self, document_id: str, dirty: bool, active: bool = True) -> dict[str, Any]:
        if self._external_sync is not None:
            self._external_sync.update_renderer_state(document_id if active else "", dirty)
        return {"ok": True}

    def file_sync_apply(self, document_id: str) -> dict[str, Any]:
        if self._external_sync is None:
            return {"ok": False, "error": "file_sync_unavailable"}
        return self._external_sync.apply_pending(document_id)

