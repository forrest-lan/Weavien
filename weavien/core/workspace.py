from __future__ import annotations

from pathlib import Path
import os
import logging
from threading import RLock
from uuid import uuid4
from copy import deepcopy
from dataclasses import replace
from weavien.contracts import Document, Workspace

from weavien.contracts import CommitAck, CommitRequest, DocumentSnapshot, UnknownDocument

from .store import DocumentStore


class DocumentWorkspace:
    """Multi-document Source workspace.

    Each open tab owns a real ``DocumentStore``. The workspace only selects the
    active Source; GUI tabs never become a second document model.
    """

    def __init__(self, text: str = "", *, path: str | None = None, document_id: str = "main") -> None:
        self._lock = RLock()
        initial = DocumentStore(document_id=document_id, text=text, path=path)
        self._stores: dict[str, DocumentStore] = {document_id: initial}
        self._order: list[str] = [document_id]
        self._active_id = document_id
        self._document_metadata: dict[str, dict] = {}
        self._recent_documents: list[str] = [path] if path else []
        self._listeners: list = []

    def subscribe(self, listener):
        """Subscribe to detached lifecycle events; returns an idempotent unsubscribe."""
        if not callable(listener):
            raise TypeError("listener must be callable")
        with self._lock:
            self._listeners.append(listener)
        active = True
        def unsubscribe():
            nonlocal active
            with self._lock:
                if active and listener in self._listeners:
                    self._listeners.remove(listener)
                active = False
        return unsubscribe

    def _emit(self, event, snapshot):
        payload = {'type': event, 'documentId': snapshot.document_id,
                   'revision': snapshot.revision, 'metadataRevision': snapshot.metadata_revision}
        for listener in tuple(self._listeners):
            try:
                listener(deepcopy(payload))
            except Exception:
                # A faulty plugin must not turn an already committed Source edit
                # into a failed acknowledgement or corrupt the document state.
                logging.getLogger(__name__).exception('workspace event listener failed: %s', event)

    def _remember_path(self, path: str | None) -> None:
        if path:
            key = self._path_key(path)
            self._recent_documents = [path] + [item for item in self._recent_documents if self._path_key(item) != key]
            self._recent_documents = self._recent_documents[:32]

    def model(self) -> Workspace:
        with self._lock:
            return Workspace(tuple(Document(snapshot) for snapshot in self.snapshots()),
                             self._active_id, tuple(self._recent_documents))

    def update_metadata(self, document_id: str, values: dict, *, expected_revision: int | None = None) -> DocumentSnapshot:
        with self._lock:
            snapshot = self._store(document_id).update_metadata(document_id, values, expected_revision=expected_revision)
            if snapshot.path:
                self._document_metadata[self._path_key(snapshot.path)] = deepcopy(snapshot.metadata)
            self._emit('document.changed', snapshot)
            return snapshot

    @property
    def active_document_id(self) -> str:
        with self._lock:
            return self._active_id

    def _new_id(self) -> str:
        return f"doc-{uuid4().hex}"

    def _store(self, document_id: str | None = None) -> DocumentStore:
        key = document_id or self._active_id
        try:
            return self._stores[key]
        except KeyError as exc:
            raise UnknownDocument(key) from exc

    def snapshot(self, document_id: str | None = None) -> DocumentSnapshot:
        with self._lock:
            return self._store(document_id).snapshot()

    def set_title(self, document_id: str, title: str) -> DocumentSnapshot:
        with self._lock:
            snapshot = self._store(document_id).set_title(document_id, title)
            if snapshot.path:
                self._document_metadata[self._path_key(snapshot.path)] = dict(snapshot.metadata)
            self._emit('document.changed', snapshot)
            return snapshot

    def recovery_state(self) -> dict:
        with self._lock:
            return {'version': 1, 'activeDocumentId': self._active_id, 'documentMetadata': deepcopy(self._document_metadata),
                    'recentDocuments': list(self._recent_documents),
                    'documents': [self._stores[key].snapshot().to_dict() for key in self._order]}

    @classmethod
    def from_recovery(cls, state: dict) -> 'DocumentWorkspace':
        if state.get('version') != 1 or not isinstance(state.get('documents'), list) or not state['documents']:
            raise ValueError('unsupported workspace recovery')
        workspace = cls()
        stores = {}
        for item in state['documents']:
            key = str(item['documentId'])
            if key in stores or not isinstance(item.get('text'), str):
                raise ValueError('invalid recovery document')
            store = DocumentStore(key, item['text'], path=item.get('path'), metadata=item.get('metadata'))
            revision, saved = int(item['revision']), int(item['savedRevision'])
            if saved < 0 or revision < saved:
                raise ValueError('invalid recovery revision')
            store._snapshot = replace(store.snapshot(), revision=revision, saved_revision=saved,
                metadata_revision=int(item.get('metadataRevision', 0)),
                created_at=str(item.get('createdAt') or store.snapshot().created_at),
                updated_at=str(item.get('updatedAt') or store.snapshot().updated_at))
            stores[key] = store
        workspace._stores = stores
        workspace._document_metadata = dict(state.get('documentMetadata') or {})
        recent = state.get('recentDocuments') or []
        if not isinstance(recent, list) or any(not isinstance(path, str) for path in recent):
            raise ValueError('invalid_recent_documents')
        workspace._recent_documents = recent[:32]
        workspace._order = list(stores)
        workspace._active_id = state.get('activeDocumentId') if state.get('activeDocumentId') in stores else workspace._order[0]
        return workspace

    def snapshots(self) -> tuple[DocumentSnapshot, ...]:
        with self._lock:
            return tuple(self._stores[key].snapshot() for key in self._order if key in self._stores)

    def commit(self, request: CommitRequest) -> CommitAck:
        # Route by document id, not by current active tab. A commit that was
        # already in flight before a UI tab switch still belongs to its Source.
        with self._lock:
            store = self._store(request.document_id)
        result = store.commit(request)
        self._emit('document.changed', store.snapshot())
        return result

    def open_text(
        self,
        text: str,
        *,
        path: str | None = None,
        metadata: dict | None = None,
        mark_saved: bool = True,
    ) -> DocumentSnapshot:
        """Compatibility API: replace the currently active Source."""
        with self._lock:
            snapshot = self._store().open_text(text, path=path, metadata=metadata, mark_saved=mark_saved)
            self._emit('document.changed', snapshot)
            return snapshot

    def reload_external(self, document_id: str, text: str, *, path: str, expected_revision: int) -> DocumentSnapshot:
        """Accept an external disk version only if the Source is still clean and unchanged."""
        with self._lock:
            store = self._store(document_id)
            current = store.snapshot(document_id)
            if self._path_key(current.path) != self._path_key(path):
                raise ValueError("external_path_mismatch")
            if current.revision != expected_revision:
                raise ValueError("external_revision_mismatch")
            if current.dirty:
                raise ValueError("external_reload_dirty")
            if current.text == text:
                return current
            snapshot = store.open_text(text, path=current.path, metadata=current.metadata, mark_saved=True)
            self._emit("document.changed", snapshot)
            return snapshot

    def relocate_paths(self, old_path: str, new_path: str) -> tuple[DocumentSnapshot, ...]:
        """Remap an entry and its open descendants without marking any edits saved."""
        old, new = Path(old_path).resolve(), Path(new_path).resolve()
        def remap(value):
            if not value:
                return value
            path = Path(value).resolve()
            if path == old or old in path.parents:
                return str(new / path.relative_to(old))
            return value
        with self._lock:
            changed = []
            # Check collisions before changing any document identity.
            destinations = [self._path_key(remap(s.path)) for s in self.snapshots() if s.path]
            if len(destinations) != len(set(destinations)):
                raise ValueError("目标路径已有打开的文档")
            for snapshot in self.snapshots():
                target = remap(snapshot.path)
                if target == snapshot.path:
                    continue
                previous = self._path_key(snapshot.path)
                updated = self._store(snapshot.document_id).relocate_path(target)
                self._document_metadata.pop(previous, None)
                self._document_metadata[self._path_key(target)] = deepcopy(updated.metadata)
                changed.append(updated)
            self._document_metadata = {self._path_key(remap(p)): metadata for p, metadata in self._document_metadata.items()}
            self._recent_documents = list(dict.fromkeys(remap(p) for p in self._recent_documents))
            for snapshot in changed:
                self._emit('document.changed', snapshot)
            return tuple(changed)

    def mark_saved(self, document_id: str | None = None, *, path: str | None = None, saved_revision: int | None = None) -> DocumentSnapshot:
        """Mark one Source as written to disk.

        The document identity is explicit for the same reason ``commit`` routes
        by ``request.document_id``: a native save round trip may straddle a UI
        tab switch, and a save acknowledgement must never land on another
        Source. ``None`` keeps the legacy active-document call working.
        """
        with self._lock:
            snapshot = self._store(document_id).mark_saved(path=path, saved_revision=saved_revision)
            self._remember_path(snapshot.path)
            if snapshot.path:
                self._document_metadata[self._path_key(snapshot.path)] = dict(snapshot.metadata)
            self._emit('document.changed', snapshot)
            return snapshot

    def new_document(self, text: str = "", *, path: str | None = None, mark_saved: bool = True) -> DocumentSnapshot:
        with self._lock:
            document_id = self._new_id()
            store = DocumentStore(document_id=document_id, text=str(text), path=path)
            if not mark_saved:
                # A newly created Source that has never been written is dirty
                # even when it is empty, so the requested revision policy is
                # applied unconditionally rather than only for non-empty text.
                store.open_text(str(text), path=path, mark_saved=False)
            self._stores[document_id] = store
            self._order.append(document_id)
            self._active_id = document_id
            snapshot = store.snapshot()
            self._emit('document.activated', snapshot)
            return snapshot

    @staticmethod
    def _path_key(path: str | None) -> str | None:
        if not path:
            return None
        try:
            return os.path.normcase(str(Path(path).expanduser().resolve()))
        except Exception:  # noqa: BLE001
            return str(path)

    def open_document(self, text: str, *, path: str | None = None, metadata: dict | None = None) -> tuple[DocumentSnapshot, bool]:
        """Open into a tab, reusing an already-open path when possible."""
        path_key = self._path_key(path)
        with self._lock:
            self._remember_path(path)
            if path_key:
                for key in self._order:
                    snap = self._stores[key].snapshot()
                    if self._path_key(snap.path) == path_key:
                        self._active_id = key
                        self._emit('document.activated', snap)
                        return snap, True
            document_id = self._new_id()
            store = DocumentStore(document_id=document_id, text=str(text), path=path,
                                  metadata=metadata if metadata is not None else self._document_metadata.get(path_key, {}))
            self._stores[document_id] = store
            self._order.append(document_id)
            self._active_id = document_id
            snapshot = store.snapshot()
            self._emit('document.activated', snapshot)
            return snapshot, False

    def activate(self, document_id: str) -> DocumentSnapshot:
        with self._lock:
            self._store(document_id)
            self._active_id = document_id
            snapshot = self._stores[document_id].snapshot()
            self._emit('document.activated', snapshot)
            return snapshot

    def close(self, document_id: str) -> tuple[DocumentSnapshot, str]:
        with self._lock:
            closed = self._store(document_id).snapshot()
            index = self._order.index(document_id)
            del self._stores[document_id]
            self._order.remove(document_id)
            if not self._order:
                replacement = self._new_id()
                self._stores[replacement] = DocumentStore(document_id=replacement, text="", path=None)
                self._order.append(replacement)
            if self._active_id == document_id:
                next_index = min(index, len(self._order) - 1)
                self._active_id = self._order[next_index]
            active = self._stores[self._active_id].snapshot()
            self._emit('document.closed', closed)
            self._emit('document.activated', active)
            return active, document_id