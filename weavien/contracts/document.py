from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Iterable
from datetime import datetime, timezone


class MutationKind(StrEnum):
    INSERT = "insert"
    DELETE = "delete"
    REPLACE = "replace"


@dataclass(frozen=True, slots=True, order=True)
class TextRange:
    """Half-open text range: ``[start, end)``."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"invalid text range: {self.start}:{self.end}")

    @property
    def length(self) -> int:
        return self.end - self.start

    def to_dict(self) -> dict[str, int]:
        return {"from": self.start, "to": self.end}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "TextRange":
        return cls(int(value.get("from", 0)), int(value.get("to", 0)))


@dataclass(frozen=True, slots=True)
class Mutation:
    """One source mutation against a transaction's base revision.

    All positions are relative to the same base document. Mutations in one
    transaction therefore never depend on the order in which the caller built
    them. ``DocumentStore`` applies them from right to left.
    """

    kind: MutationKind
    range: TextRange
    text: str = ""

    def __post_init__(self) -> None:
        if self.kind is MutationKind.INSERT and self.range.length != 0:
            raise ValueError("insert mutation requires an empty range")
        if self.kind is MutationKind.DELETE and self.text:
            raise ValueError("delete mutation must not contain text")

    @classmethod
    def insert(cls, position: int, text: str) -> "Mutation":
        return cls(MutationKind.INSERT, TextRange(position, position), str(text))

    @classmethod
    def delete(cls, start: int, end: int) -> "Mutation":
        return cls(MutationKind.DELETE, TextRange(start, end), "")

    @classmethod
    def replace(cls, start: int, end: int, text: str) -> "Mutation":
        return cls(MutationKind.REPLACE, TextRange(start, end), str(text))

    def replacement_text(self) -> str:
        return "" if self.kind is MutationKind.DELETE else self.text

    def to_dict(self) -> dict[str, Any]:
        return {
            "op": self.kind.value,
            "range": self.range.to_dict(),
            "text": self.text,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Mutation":
        kind = MutationKind(str(value.get("op") or "replace"))
        text_range = TextRange.from_dict(dict(value.get("range") or {}))
        text = str(value.get("text") or "")
        return cls(kind, text_range, text)


@dataclass(frozen=True, slots=True)
class DocumentSnapshot:
    document_id: str
    text: str
    revision: int
    saved_revision: int
    path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    metadata_revision: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def dirty(self) -> bool:
        return self.revision != self.saved_revision

    def to_dict(self) -> dict[str, Any]:
        from .metadata import document_identity
        identity = document_identity(self.text, self.path, self.metadata)
        return {
            "documentId": self.document_id,
            "text": self.text,
            "revision": self.revision,
            "savedRevision": self.saved_revision,
            "dirty": self.dirty,
            "isEmpty": not self.text,
            "path": self.path,
            "metadata": dict(self.metadata),
            "metadataRevision": self.metadata_revision,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            **identity,
        }


@dataclass(frozen=True, slots=True)
class CommitRequest:
    document_id: str
    base_revision: int
    mutations: tuple[Mutation, ...]
    origin: str = "editor"
    transaction_id: str | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CommitRequest":
        raw = value.get("mutations") or []
        mutations = tuple(Mutation.from_dict(item) for item in raw)
        return cls(
            document_id=str(value.get("documentId") or "main"),
            base_revision=int(value.get("baseRevision", 0)),
            mutations=mutations,
            origin=str(value.get("origin") or "editor"),
            transaction_id=(str(value["transactionId"]) if value.get("transactionId") else None),
        )


@dataclass(frozen=True, slots=True)
class CommitAck:
    ok: bool
    document_id: str
    base_revision: int
    revision: int
    transaction_id: str | None = None
    reason: str | None = None
    applied: tuple[Mutation, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "documentId": self.document_id,
            "baseRevision": self.base_revision,
            "revision": self.revision,
            "transactionId": self.transaction_id,
            "reason": self.reason,
            "applied": [item.to_dict() for item in self.applied],
        }


def validate_mutation_batch(mutations: Iterable[Mutation], document_length: int) -> tuple[Mutation, ...]:
    """Validate one base-relative mutation batch.

    Overlapping ranges are rejected. Adjacent ranges are fine. Inserts at the
    same position are intentionally rejected in alpha1 so transaction order is
    never ambiguous.
    """

    items = tuple(mutations)
    for item in items:
        if item.range.end > document_length:
            raise ValueError("mutation range exceeds document length")

    ordered = sorted(items, key=lambda item: (item.range.start, item.range.end))
    previous: Mutation | None = None
    for item in ordered:
        if previous is not None:
            if item.range.start < previous.range.end:
                raise ValueError("overlapping mutations are not allowed")
            if (
                item.range.start == previous.range.start
                and item.range.length == 0
                and previous.range.length == 0
            ):
                raise ValueError("multiple inserts at the same position are ambiguous")
        previous = item
    return items
