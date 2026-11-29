from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from .document import DocumentSnapshot, Mutation
from .structure import StructureNode


class InteractionError(ValueError):
    """Shared contract-level rejection used across core and interfaces."""


@dataclass(frozen=True, slots=True)
class InteractionIntent:
    document_id: str
    revision: int
    type: str
    item_id: str
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "InteractionIntent":
        return cls(
            document_id=str(value.get("documentId") or "main"),
            revision=int(value.get("revision", 0)),
            type=str(value.get("type") or ""),
            item_id=str(value.get("itemId") or ""),
            data=dict(value.get("data") or {}),
        )


@dataclass(frozen=True, slots=True)
class InteractionResolution:
    document_id: str
    revision: int
    intent_type: str
    item_id: str
    mutations: tuple[Mutation, ...]
    commit: str = "immediate"

    def to_dict(self) -> dict[str, Any]:
        return {
            "documentId": self.document_id,
            "revision": self.revision,
            "intentType": self.intent_type,
            "itemId": self.item_id,
            "mutations": [mutation.to_dict() for mutation in self.mutations],
            "commit": self.commit,
        }


@runtime_checkable
class InteractionHandlerPort(Protocol):
    intent_type: str
    node_type: str

    def mutations_for(
        self,
        snapshot: DocumentSnapshot,
        node: StructureNode,
        intent: InteractionIntent,
    ) -> tuple[Mutation, ...]: ...


@runtime_checkable
class InteractionPort(Protocol):
    def resolve(self, snapshot: DocumentSnapshot, intent: InteractionIntent) -> InteractionResolution: ...
