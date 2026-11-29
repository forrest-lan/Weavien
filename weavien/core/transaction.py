from __future__ import annotations

from uuid import uuid4

from weavien.contracts import CommitRequest, Mutation


class DocumentTransaction:
    """OO transaction builder for Python-side clients and tools."""

    def __init__(self, document_id: str, base_revision: int, *, origin: str = "python") -> None:
        self.document_id = str(document_id)
        self.base_revision = int(base_revision)
        self.origin = str(origin)
        self.transaction_id = uuid4().hex
        self._mutations: list[Mutation] = []
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("transaction is already closed")

    def insert(self, position: int, text: str) -> "DocumentTransaction":
        self._ensure_open()
        self._mutations.append(Mutation.insert(position, text))
        return self

    def delete(self, start: int, end: int) -> "DocumentTransaction":
        self._ensure_open()
        self._mutations.append(Mutation.delete(start, end))
        return self

    def replace(self, start: int, end: int, text: str) -> "DocumentTransaction":
        self._ensure_open()
        self._mutations.append(Mutation.replace(start, end, text))
        return self

    def build(self) -> CommitRequest:
        self._ensure_open()
        return CommitRequest(
            document_id=self.document_id,
            base_revision=self.base_revision,
            mutations=tuple(self._mutations),
            origin=self.origin,
            transaction_id=self.transaction_id,
        )

    def close(self) -> None:
        self._closed = True
