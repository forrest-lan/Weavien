from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from .document import CommitAck, CommitRequest, DocumentSnapshot


class UnknownDocument(KeyError):
    """A document-scoped request named a document that is not open.

    Named domain error instead of a bare ``KeyError`` so the interface layer can
    map it to an explicit protocol result rather than stringifying it. It stays a
    ``KeyError`` subclass so existing callers keep working.
    """

    def __init__(self, document_id: object) -> None:
        super().__init__(f"unknown document: {document_id}")
        self.document_id = str(document_id)


class WorkspaceUnavailable(RuntimeError):
    """The active store cannot provide the requested workspace capability."""


@runtime_checkable
class DocumentStorePort(Protocol):
    """Single Source store.

    Every member is document-explicit where identity matters: ``mark_saved``
    takes the document it applies to, exactly like ``commit`` routes by
    ``request.document_id``. No implementation may resolve a write against an
    implicit "currently active" document.
    """

    def snapshot(self, document_id: str | None = None) -> DocumentSnapshot: ...
    def commit(self, request: CommitRequest) -> CommitAck: ...
    def open_text(
        self,
        text: str,
        *,
        path: str | None = None,
        metadata: dict[str, Any] | None = None,
        mark_saved: bool = True,
    ) -> DocumentSnapshot: ...
    def mark_saved(self, document_id: str | None = None, *, path: str | None = None, saved_revision: int | None = None) -> DocumentSnapshot: ...
    def set_title(self, document_id: str, title: str) -> DocumentSnapshot: ...
    def update_metadata(self, document_id: str, values: dict, *, expected_revision: int | None = None) -> DocumentSnapshot: ...


@runtime_checkable
class DocumentWorkspacePort(DocumentStorePort, Protocol):
    """Multi-document Source workspace capability."""

    @property
    def active_document_id(self) -> str: ...

    def snapshots(self) -> tuple[DocumentSnapshot, ...]: ...
    def model(self): ...
    def new_document(
        self,
        text: str = "",
        *,
        path: str | None = None,
        mark_saved: bool = True,
    ) -> DocumentSnapshot: ...
    def open_document(
        self,
        text: str,
        *,
        path: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[DocumentSnapshot, bool]: ...
    def activate(self, document_id: str) -> DocumentSnapshot: ...
    def close(self, document_id: str) -> tuple[DocumentSnapshot, str]: ...


@runtime_checkable
class ExtensionCatalogPort(Protocol):
    def manifests(self) -> tuple[object, ...]: ...
