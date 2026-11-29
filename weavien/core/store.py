from __future__ import annotations

from dataclasses import replace
from threading import RLock
from typing import Any
from copy import deepcopy
from datetime import datetime, timezone
from weavien.contracts.metadata import validate_metadata

from weavien.contracts import CommitAck, CommitRequest, DocumentSnapshot, Mutation, UnknownDocument
from weavien.contracts.document import validate_mutation_batch

from .transaction import DocumentTransaction


class DocumentStore:
    """Committed structured-text store.

    The store owns committed source and revision numbers. Editors may maintain a
    local working copy, but every external write is reconciled through a commit
    against a base revision.
    """

    def __init__(
        self,
        document_id: str = "main",
        text: str = "",
        *,
        path: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._lock = RLock()
        self._snapshot = DocumentSnapshot(
            document_id=str(document_id),
            text=str(text),
            revision=0,
            saved_revision=0,
            path=path,
            metadata=validate_metadata(metadata or {}),
        )

    def snapshot(self, document_id: str | None = None) -> DocumentSnapshot:
        """Copy the confirmed snapshot.

        The identity parameter exists because projection is document-scoped: the
        interface asks for one document's snapshot, and a single-document store
        must reject a request addressed to a different Source instead of
        answering with its own content.
        """
        with self._lock:
            if document_id is not None and str(document_id) != self._snapshot.document_id:
                raise UnknownDocument(document_id)
            snap = self._snapshot
            return replace(snap, metadata=deepcopy(snap.metadata))

    def begin(self, *, origin: str = "python") -> DocumentTransaction:
        snap = self.snapshot()
        return DocumentTransaction(snap.document_id, snap.revision, origin=origin)

    def set_title(self, document_id: str, title: str) -> DocumentSnapshot:
        return self.update_metadata(document_id, {'title': str(title).strip()})

    def update_metadata(self, document_id: str, values: dict, *, expected_revision: int | None = None) -> DocumentSnapshot:
        values = validate_metadata(values)
        with self._lock:
            self.snapshot(document_id)
            if expected_revision is not None and expected_revision != self._snapshot.metadata_revision:
                raise ValueError('metadata_revision_mismatch')
            metadata = deepcopy(self._snapshot.metadata)
            for key, value in values.items():
                if value is None: metadata.pop(key, None)
                else: metadata[key] = value
            if metadata != self._snapshot.metadata:
                self._snapshot = replace(self._snapshot, metadata=metadata,
                    metadata_revision=self._snapshot.metadata_revision + 1,
                    updated_at=datetime.now(timezone.utc).isoformat())
            return self.snapshot()

    def open_text(
        self,
        text: str,
        *,
        path: str | None = None,
        metadata: dict[str, Any] | None = None,
        mark_saved: bool = True,
    ) -> DocumentSnapshot:
        with self._lock:
            next_revision = self._snapshot.revision + 1
            saved_revision = next_revision if mark_saved else self._snapshot.saved_revision
            self._snapshot = DocumentSnapshot(
                document_id=self._snapshot.document_id,
                text=str(text),
                revision=next_revision,
                saved_revision=saved_revision,
                path=path,
                metadata=validate_metadata(metadata or {}),
                metadata_revision=self._snapshot.metadata_revision + 1,
                created_at=self._snapshot.created_at,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            return self.snapshot()

    def relocate_path(self, path: str) -> DocumentSnapshot:
        """Change filesystem identity only; Source/history/saved revision stay intact."""
        with self._lock:
            self._snapshot = replace(self._snapshot, path=path)
            return self.snapshot()

    def mark_saved(self, document_id: str | None = None, *, path: str | None = None, saved_revision: int | None = None) -> DocumentSnapshot:
        """Mark this Source as written to disk.

        A single-document store validates the identity it was given instead of
        silently accepting a write that was addressed to another document.
        """
        with self._lock:
            if document_id is not None and str(document_id) != self._snapshot.document_id:
                raise UnknownDocument(document_id)
            revision = self._snapshot.revision if saved_revision is None else saved_revision
            if isinstance(revision, bool) or not isinstance(revision, int) or not 0 <= revision <= self._snapshot.revision:
                raise ValueError('invalid_saved_revision')
            self._snapshot = replace(
                self._snapshot,
                saved_revision=revision,
                path=self._snapshot.path if path is None else path,
            )
            return self.snapshot()

    def commit(self, request: CommitRequest) -> CommitAck:
        with self._lock:
            current = self._snapshot
            if request.document_id != current.document_id:
                return CommitAck(
                    ok=False,
                    document_id=current.document_id,
                    base_revision=request.base_revision,
                    revision=current.revision,
                    transaction_id=request.transaction_id,
                    reason="document_mismatch",
                )
            if request.base_revision != current.revision:
                return CommitAck(
                    ok=False,
                    document_id=current.document_id,
                    base_revision=request.base_revision,
                    revision=current.revision,
                    transaction_id=request.transaction_id,
                    reason="revision_conflict",
                )

            try:
                mutations = validate_mutation_batch(request.mutations, len(current.text))
                next_text = self._apply_batch(current.text, mutations)
            except (TypeError, ValueError) as exc:
                return CommitAck(
                    ok=False,
                    document_id=current.document_id,
                    base_revision=request.base_revision,
                    revision=current.revision,
                    transaction_id=request.transaction_id,
                    reason=f"invalid_mutation:{exc}",
                )

            if next_text == current.text:
                ack = CommitAck(
                    ok=True,
                    document_id=current.document_id,
                    base_revision=current.revision,
                    revision=current.revision,
                    transaction_id=request.transaction_id,
                    applied=mutations,
                )
                return ack

            next_revision = current.revision + 1
            self._snapshot = replace(current, text=next_text, revision=next_revision,
                                     updated_at=datetime.now(timezone.utc).isoformat())
            return CommitAck(
                ok=True,
                document_id=current.document_id,
                base_revision=current.revision,
                revision=next_revision,
                transaction_id=request.transaction_id,
                applied=mutations,
            )

    @staticmethod
    def _apply_batch(text: str, mutations: tuple[Mutation, ...]) -> str:
        result = text
        # Base-relative offsets stay valid by applying from right to left.
        for item in sorted(mutations, key=lambda value: (value.range.start, value.range.end), reverse=True):
            start, end = item.range.start, item.range.end
            result = result[:start] + item.replacement_text() + result[end:]
        return result
