from __future__ import annotations

from collections.abc import Iterable

from weavien.contracts import (
    DocumentSnapshot,
    InteractionError,
    InteractionHandlerPort,
    InteractionIntent,
    InteractionPort,
    InteractionResolution,
    StructureParserPort,
)


class InteractionHandlerRegistry:
    """Core registry for semantic interaction contracts."""

    def __init__(self, handlers: Iterable[InteractionHandlerPort] = ()) -> None:
        self._handlers: dict[str, InteractionHandlerPort] = {}
        for handler in handlers:
            self.register(handler)

    def register(self, handler: InteractionHandlerPort, *, replace: bool = False) -> None:
        key = str(handler.intent_type)
        if not key:
            raise ValueError("interaction handler intent_type is required")
        if key in self._handlers and not replace:
            raise ValueError(f"interaction handler already registered: {key}")
        self._handlers[key] = handler

    def unregister(self, intent_type: str) -> InteractionHandlerPort | None:
        return self._handlers.pop(str(intent_type), None)

    def get(self, intent_type: str) -> InteractionHandlerPort | None:
        return self._handlers.get(str(intent_type))

    def intent_types(self) -> tuple[str, ...]:
        return tuple(self._handlers)


class InteractionService(InteractionPort):
    """Structure-first semantic interaction resolver.

    It never edits source. It validates one intent against an exact confirmed
    snapshot and returns contract-level mutations for the editor client.
    """

    def __init__(self, parser: StructureParserPort, handlers: InteractionHandlerRegistry) -> None:
        self.parser = parser
        self.handlers = handlers

    def resolve(self, snapshot: DocumentSnapshot, intent: InteractionIntent) -> InteractionResolution:
        if intent.document_id != snapshot.document_id:
            raise InteractionError("document_mismatch")
        if intent.revision != snapshot.revision:
            raise InteractionError("revision_mismatch")
        if not intent.type or not intent.item_id:
            raise InteractionError("invalid_intent")

        handler = self.handlers.get(intent.type)
        if handler is None:
            raise InteractionError("unknown_intent")

        document = self.parser.parse(snapshot)
        node = next((candidate for candidate in document.walk() if candidate.id == intent.item_id), None)
        if node is None:
            raise InteractionError("interaction_item_not_found")
        if node.type != handler.node_type:
            raise InteractionError("intent_item_type_mismatch")

        mutations = handler.mutations_for(snapshot, node, intent)
        return InteractionResolution(
            document_id=snapshot.document_id,
            revision=snapshot.revision,
            intent_type=intent.type,
            item_id=intent.item_id,
            mutations=mutations,
            commit="immediate",
        )
