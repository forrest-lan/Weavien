from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from .document import DocumentSnapshot, TextRange
from .structure import StructureNode


class RenderKind(StrEnum):
    UNIT = "unit"
    BLOCK = "block"


class RenderMode(StrEnum):
    DECORATE = "decorate"
    REPLACE = "replace"


class SourceVisibility(StrEnum):
    ALWAYS = "always"
    ON_INTERACTION = "on-interaction"
    HIDDEN = "hidden"


class IntentScope(StrEnum):
    VIEW = "view"
    DOCUMENT = "document"


@dataclass(frozen=True, slots=True)
class PresentationBehavior:
    mode: RenderMode = RenderMode.DECORATE
    source_visibility: SourceVisibility = SourceVisibility.ALWAYS
    atomic: bool = False
    editable: bool = True
    intent: str | None = None
    intent_scope: IntentScope = IntentScope.DOCUMENT

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "sourceVisibility": self.source_visibility.value,
            "atomic": self.atomic,
            "editable": self.editable,
            "intent": self.intent,
            "intentScope": self.intent_scope.value,
        }


@dataclass(frozen=True, slots=True)
class PresentationContext:
    """Revision-bound document context available to presentation plugins.

    This contains document identity and location only. It carries no Store,
    Interface, renderer, editor-backend, or filesystem authority.
    """

    document_id: str
    revision: int
    path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_snapshot(cls, snapshot: DocumentSnapshot) -> "PresentationContext":
        return cls(
            document_id=snapshot.document_id,
            revision=snapshot.revision,
            path=snapshot.path,
            metadata=dict(snapshot.metadata),
        )


@dataclass(frozen=True, slots=True)
class PresentationItem:
    id: str
    kind: RenderKind
    source: TextRange
    renderer: str
    data: dict[str, Any] = field(default_factory=dict)
    behavior: PresentationBehavior = field(default_factory=PresentationBehavior)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "source": self.source.to_dict(),
            "renderer": self.renderer,
            "data": dict(self.data),
            "behavior": self.behavior.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class PresentationUpdate:
    document_id: str
    revision: int
    items: tuple[PresentationItem, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "documentId": self.document_id,
            "revision": self.revision,
            "items": [item.to_dict() for item in self.items],
        }


@runtime_checkable
class PresentationPluginPort(Protocol):
    node_type: str
    def present(self, node: StructureNode) -> PresentationItem: ...


@runtime_checkable
class ContextualPresentationPluginPort(Protocol):
    """Optional additive presentation capability.

    Existing plugins keep the original ``present(node)`` contract. Plugins that
    need revision-bound document context may additionally implement this port.
    """

    def present_with_context(
        self, node: StructureNode, context: PresentationContext
    ) -> PresentationItem: ...


@runtime_checkable
class PresentationPort(Protocol):
    def build(self, snapshot: DocumentSnapshot) -> PresentationUpdate: ...
