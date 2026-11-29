from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Iterator, Protocol, runtime_checkable

from .document import DocumentSnapshot, TextRange


class StructureKind(StrEnum):
    UNIT = "unit"
    BLOCK = "block"


@dataclass(frozen=True, slots=True)
class StructureNode:
    """One semantic structure projected from source text.

    Nodes never own source text. ``source`` is a half-open range into one exact
    document revision.
    """

    id: str
    type: str
    kind: StructureKind
    source: TextRange
    attrs: dict[str, Any] = field(default_factory=dict)
    children: tuple["StructureNode", ...] = ()

    def walk(self) -> Iterator["StructureNode"]:
        yield self
        for child in self.children:
            yield from child.walk()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "kind": self.kind.value,
            "source": self.source.to_dict(),
            "attrs": dict(self.attrs),
            "children": [child.to_dict() for child in self.children],
        }


@dataclass(frozen=True, slots=True)
class StructuredDocument:
    document_id: str
    revision: int
    source_length: int
    nodes: tuple[StructureNode, ...] = ()

    def walk(self) -> Iterator[StructureNode]:
        for node in self.nodes:
            yield from node.walk()

    def to_dict(self) -> dict[str, Any]:
        return {
            "documentId": self.document_id,
            "revision": self.revision,
            "sourceLength": self.source_length,
            "nodes": [node.to_dict() for node in self.nodes],
        }


@runtime_checkable
class StructureParserPort(Protocol):
    """Contract implemented by a structured-text parser extension."""

    def parse(self, snapshot: DocumentSnapshot) -> StructuredDocument: ...
