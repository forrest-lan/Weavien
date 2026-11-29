from __future__ import annotations

import logging
from typing import Any

from weavien.contracts import (
    BehaviorPort,
    CommitRequest,
    DocumentSnapshot,
    DocumentStorePort,
    DocumentWorkspacePort,
    ExtensionCatalogPort,
    InteractionError,
    InteractionIntent,
    InteractionPort,
    PresentationPort,
    UnknownDocument,
    WorkspaceUnavailable,
)

from .offset_space import convert_offsets

logger = logging.getLogger(__name__)


class SingleDocumentWorkspace:
    """Adapt a single-document store to the workspace port.

    Multi-document capability is a declared contract, not something the
    interface may probe for at call time. A store that does not provide it is
    wrapped exactly once, here, and the missing capability is reported as an
    explicit ``WorkspaceUnavailable`` result.
    """

    def __init__(self, store: DocumentStorePort) -> None:
        self._store = store

    @property
    def active_document_id(self) -> str:
        return self._store.snapshot().document_id

    def snapshot(self, document_id: str | None = None) -> DocumentSnapshot:
        snapshot = self._store.snapshot()
        if document_id is not None and str(document_id) != snapshot.document_id:
            raise UnknownDocument(document_id)
        return snapshot

    def snapshots(self) -> tuple[DocumentSnapshot, ...]:
        return (self._store.snapshot(),)

    def commit(self, request: CommitRequest):
        return self._store.commit(request)

    def open_text(
        self,
        text: str,
        *,
        path: str | None = None,
        metadata: dict[str, Any] | None = None,
        mark_saved: bool = True,
    ) -> DocumentSnapshot:
        return self._store.open_text(text, path=path, metadata=metadata, mark_saved=mark_saved)

    def reload_external(self, document_id: str, text: str, *, path: str, expected_revision: int) -> DocumentSnapshot:
        current = self.snapshot(document_id)
        from pathlib import Path
        if not current.path or str(Path(current.path).expanduser().resolve()) != str(Path(path).expanduser().resolve()):
            raise ValueError("external_path_mismatch")
        if current.revision != expected_revision:
            raise ValueError("external_revision_mismatch")
        if current.dirty:
            raise ValueError("external_reload_dirty")
        if current.text == text:
            return current
        return self._store.open_text(text, path=current.path, metadata=current.metadata, mark_saved=True)

    def mark_saved(self, document_id: str | None = None, *, path: str | None = None, saved_revision: int | None = None) -> DocumentSnapshot:
        return self._store.mark_saved(document_id, path=path, saved_revision=saved_revision)

    def new_document(self, text: str = "", *, path: str | None = None, mark_saved: bool = True) -> DocumentSnapshot:
        # A single Source can only be replaced in place; the document identity
        # stays stable because this store owns exactly one document.
        return self._store.open_text(str(text), path=path, mark_saved=mark_saved)

    def open_document(
        self,
        text: str,
        *,
        path: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[DocumentSnapshot, bool]:
        return self._store.open_text(text, path=path, metadata=metadata, mark_saved=True), False

    def activate(self, document_id: str) -> DocumentSnapshot:
        return self.snapshot(document_id)

    def close(self, document_id: str) -> tuple[DocumentSnapshot, str]:
        raise WorkspaceUnavailable("single document store cannot close documents")

    def set_title(self, document_id: str, title: str) -> DocumentSnapshot:
        return self._store.set_title(document_id, title)

    def update_metadata(self, document_id: str, values: dict, *, expected_revision: int | None = None) -> DocumentSnapshot:
        return self._store.update_metadata(document_id, values, expected_revision=expected_revision)


# Workspace capability is decided once, here. Protocols that carry data members
# are not a reliable instance-check target across Python versions, and probing
# capability per call is exactly what this adapter removes.
_WORKSPACE_METHODS = ("snapshots", "new_document", "open_document", "activate", "close")


def declares_workspace_capability(store: object) -> bool:
    """True when a store provides every multi-document workspace member."""
    return all(callable(getattr(store, name, None)) for name in _WORKSPACE_METHODS)


def as_workspace(store: DocumentStorePort | DocumentWorkspacePort) -> DocumentWorkspacePort:
    """Return the workspace capability of a store, adapting it once if needed."""
    if declares_workspace_capability(store):
        return store  # type: ignore[return-value]
    return SingleDocumentWorkspace(store)


class DocumentProtocolAPI:
    """Transport-facing API adapter.

    This interface knows contract ports only. It does not import or instantiate
    concrete core services or extensions.
    """

    METHODS = frozenset({
        "document_snapshot",
        "document_commit",
        "document_open_text",
        "document_reload_external",
        "document_mark_saved",
        "document_relocate_paths",
        "document_list",
        "document_new",
        "document_open_new",
        "document_activate",
        "document_close",
        "document_set_title",
        "document_get_metadata",
        "document_update_metadata",
        "product_workspace",
        "product_document_context",
        "product_proposal_create",
        "product_proposal_confirm",
        "product_proposal_apply",
        "product_document_save",
        "product_review_set",
        "product_extension_list",
        "product_plugin_status",
        "product_plugin_set_enabled",
        "product_command_list",
        "product_contribution_list",
        "product_shell_snapshot",
        "product_command_run",
        "product_tool_list",
        "product_tool_run",
        "behavior_get",
        "presentation_get",
        "interaction_resolve",
        "extension_info",
        "protocol_info",
    })

    def __init__(
        self,
        store: DocumentStorePort | DocumentWorkspacePort,
        presentation: PresentationPort,
        behavior: BehaviorPort,
        interaction: InteractionPort | None = None,
        extensions: ExtensionCatalogPort | None = None,
        product=None,
        product_extensions=None,
    ) -> None:
        self.store = as_workspace(store)
        self.presentation = presentation
        self.behavior = behavior
        self.interaction = interaction
        self.extensions = extensions
        self.product = product
        self.product_extensions = product_extensions

    def _product(self):
        if self.product is None: raise ValueError('product_model_unavailable')
        return self.product

    def product_workspace(self):
        return {'ok': True, 'workspace': self._product().workspace()}

    def product_document_context(self, document_id, revision, selection, cursor, scope, task):
        return {'ok': True, 'context': self._product().context(document_id, revision, selection, cursor, scope, task)}

    def product_proposal_create(self, context_id, text, mode='replace', result_complete=True):
        return {'ok': True, 'proposal': self._product().propose(context_id, text, mode, result_complete)}

    def product_proposal_confirm(self, proposal_id):
        return {'ok': True, 'confirmation': self._product().confirm(proposal_id)}

    def product_proposal_apply(self, proposal_id, confirmation):
        return {'ok': True, 'application': self._product().apply(proposal_id, confirmation)}

    def product_document_save(self, document_id, path=None):
        return self._product().save(document_id, path)

    def product_review_set(self, context_id, issues):
        return {'ok': True, 'review': self._product().set_review(context_id, issues)}

    def product_extension_list(self):
        manifests = [manifest.to_dict() for manifest in self.product_extensions.manifests()] if self.product_extensions else []
        return {'ok': True, 'apiVersion': 1, 'extensions': manifests,
                'content': [item for item in manifests if item['type'] in ('core', 'language')],
                'product': [item for item in manifests if item['type'] not in ('core', 'language')]}

    def product_plugin_status(self, extension_id=None):
        if not self.product_extensions: return {'ok': True, 'plugins': []}
        value = self.product_extensions.status(extension_id)
        return {'ok': True, 'plugin': value} if extension_id is not None else {'ok': True, 'plugins': value}

    def product_plugin_set_enabled(self, extension_id, enabled):
        if not self.product_extensions: raise ValueError('product_extensions_unavailable')
        state = self.product_extensions.set_user_enabled(str(extension_id), enabled)
        return {'ok': True, 'plugin': state}

    def product_command_list(self):
        commands = self.product_extensions.contributions('commands') if self.product_extensions else {}
        return {'ok': True, 'commands': [{'id': key, 'owner': owner} for key, owner in commands.items()]}

    def product_contribution_list(self, kind):
        """Project active, serialisable shell contribution descriptors."""
        if kind not in ('panels', 'renderers'):
            raise ValueError('only panel and renderer descriptors are public')
        if not self.product_extensions:
            return {'ok': True, 'kind': str(kind), 'contributions': []}
        return {'ok': True, 'kind': kind, 'contributions':
                self.product_extensions.shell_snapshot()['contributions'][kind]}

    def product_shell_snapshot(self, generation=None):
        if not self.product_extensions:
            return {'ok': True, 'generation': 0, 'contributions':
                    {kind: [] for kind in ('commands', 'panels', 'renderers', 'services', 'integrations', 'tools')}}
        return self.product_extensions.shell_snapshot(generation)

    def product_command_run(self, command_id, *args):
        if not self.product_extensions: raise ValueError('product_extensions_unavailable')
        return {'ok': True, 'result': self.product_extensions.run_command(str(command_id), *args)}

    def product_tool_list(self):
        tools = self.product_extensions.contributions('tools') if self.product_extensions else {}
        return {'ok': True, 'tools': [{'id': key, 'owner': owner} for key, owner in tools.items()]}

    def product_tool_run(self, tool_id, arguments, grants=None, document_id=None, revision=None, confirmed=False, timeout=30):
        """Browser transport may call read-only tools, never grant itself permissions.

        Tool grants and confirmation flags received from JavaScript are untrusted.
        Privileged/side-effecting tools require a separate trusted Agent host and
        an author-grant protocol; a caller-provided ``confirmed`` is not one.
        """
        if not self.product_extensions: raise ValueError('product_extensions_unavailable')
        tool = self.product_extensions.contribution('tools', str(tool_id))
        if tool.side_effects or set(tool.permissions) - {'document.read'}:
            raise PermissionError('trusted_agent_required')
        if document_id is None:
            raise ValueError('document_id_required')
        if self.store.active_document_id != str(document_id):
            raise ValueError('document_mismatch')
        import asyncio
        return asyncio.run(self.product_extensions.invoke_tool(str(tool_id), arguments,
            grants=('document.read',), document_id=document_id, revision=revision,
            confirmed=False, timeout=timeout))

    def close(self):
        """Release product contributions owned by this composition root."""
        return self.product_extensions.dispose_all() if self.product_extensions else []

    def invoke(self, method: str, args: list[Any] | None = None) -> Any:
        if method not in self.METHODS:
            return {"ok": False, "error": f"unknown method: {method}"}
        try:
            return getattr(self, method)(*(args or []))
        except InteractionError as exc:
            # Expected semantic rejection: the message is part of the protocol.
            return {"ok": False, "error": str(exc)}
        except (TypeError, ValueError) as exc:
            # Malformed payload or a rejected proposal is a protocol verdict, not
            # a kernel fault: handlers validate intent data and raise ValueError
            # (for example TableData.from_payload). Reporting that as
            # internal_error would hide a semantic rejection behind a traceback.
            return {"ok": False, "error": "invalid_payload", "reason": str(exc)}
        except UnknownDocument as exc:
            return {"ok": False, "error": "unknown_document", "documentId": exc.document_id}
        except WorkspaceUnavailable as exc:
            return {"ok": False, "error": "workspace_unavailable", "reason": str(exc)}
        except Exception:
            # Unexpected failure: log the real cause, never leak it as protocol text.
            logger.exception("document protocol method failed: %s", method)
            return {"ok": False, "error": "internal_error"}

    def protocol_info(self) -> dict[str, Any]:
        return {
            "ok": True,
            "name": "Weavien Document Protocol",
            "version": "0.7",
            "model": "revision+mutation+commit+ack+behavior+structure+presentation+extension-contract+scoped-intent+temp-view",
        }

    def extension_info(self) -> dict[str, Any]:
        manifests = () if self.product_extensions is None else self.product_extensions.manifests()
        return {"ok": True, "extensions": [item.to_dict() for item in manifests]}

    def behavior_get(self) -> dict[str, Any]:
        return {"ok": True, "behavior": self.behavior.current().to_dict()}

    def document_snapshot(self) -> dict[str, Any]:
        return {"ok": True, "snapshot": self.store.snapshot().to_dict()}

    def document_set_title(self, document_id: str, title: str) -> dict[str, Any]:
        return {'ok': True, 'snapshot': self.store.set_title(document_id, title).to_dict()}

    def document_get_metadata(self, document_id: str) -> dict[str, Any]:
        from weavien.contracts import Document
        document = Document(self.store.snapshot(document_id))
        return {'ok': True, 'document': document.to_dict()}

    def document_update_metadata(self, document_id: str, values: dict, expected_revision: int | None = None) -> dict[str, Any]:
        snapshot = self.store.update_metadata(document_id, values, expected_revision=expected_revision)
        return {'ok': True, 'snapshot': snapshot.to_dict()}

    def document_commit(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            return {"ok": False, "error": "invalid_payload", "reason": "commit payload must be an object"}
        # Client positions are UTF-16 code units; the kernel counts code points.
        # The base revision names the exact text those offsets were measured
        # against, so a mismatch is left for the store to reject as usual.
        current = self.store.snapshot(str(payload.get("documentId") or "main"))
        base_text = current.text if int(payload.get("baseRevision", 0)) == current.revision else None
        if base_text is not None:
            payload = convert_offsets(payload, base_text, direction="in")
        request = CommitRequest.from_dict(payload)
        ack = self.store.commit(request)
        ack_payload = ack.to_dict()
        if ack.ok:
            # Applied mutations still refer to the base Source, not settled text.
            ack_payload = convert_offsets(ack_payload, current.text, direction="out")
        return {"ok": ack.ok, "ack": ack_payload}

    def document_open_text(self, text: str, path: str | None = None) -> dict[str, Any]:
        snapshot = self.store.open_text(text, path=path, mark_saved=True)
        return {"ok": True, "snapshot": snapshot.to_dict()}

    def document_reload_external(self, document_id: str, text: str, path: str, expected_revision: int) -> dict[str, Any]:
        snapshot = self.store.reload_external(str(document_id), str(text), path=str(path), expected_revision=int(expected_revision))
        return {"ok": True, "snapshot": snapshot.to_dict()}

    def document_relocate_paths(self, old_path: str, new_path: str) -> dict[str, Any]:
        snapshots = self.store.relocate_paths(old_path, new_path)
        return {"ok": True, "documents": [s.to_dict() for s in snapshots]}

    def document_mark_saved(self, document_id: str | None = None, path: str | None = None, saved_revision: int | None = None) -> dict[str, Any]:
        # Native save can finish after newer edits: acknowledge only the
        # exact revision whose Source bytes were written to disk.
        snapshot = self.store.mark_saved(document_id, path=path, saved_revision=saved_revision)
        return {"ok": True, "snapshot": snapshot.to_dict()}

    def document_list(self) -> dict[str, Any]:
        items = self.store.snapshots()
        return {
            "ok": True,
            "documents": [item.to_dict() for item in items],
            "activeDocumentId": self.store.active_document_id,
        }

    def document_new(self) -> dict[str, Any]:
        snapshot = self.store.new_document("", path=None, mark_saved=True)
        return {"ok": True, "snapshot": snapshot.to_dict()}

    def document_open_new(self, text: str, path: str | None = None) -> dict[str, Any]:
        snapshot, reused = self.store.open_document(text, path=path)
        return {"ok": True, "snapshot": snapshot.to_dict(), "reused": reused}

    def document_activate(self, document_id: str) -> dict[str, Any]:
        snapshot = self.store.activate(str(document_id))
        return {"ok": True, "snapshot": snapshot.to_dict()}

    def document_close(self, document_id: str) -> dict[str, Any]:
        snapshot, closed_id = self.store.close(str(document_id))
        return {"ok": True, "closedDocumentId": closed_id, "snapshot": snapshot.to_dict()}

    def interaction_resolve(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.interaction is None:
            return {"ok": False, "error": "interaction_unavailable"}
        if not isinstance(payload, dict):
            return {"ok": False, "error": "invalid_payload", "reason": "intent payload must be an object"}
        intent = InteractionIntent.from_dict(payload)
        snapshot = self.store.snapshot(intent.document_id or None)
        if intent.revision != snapshot.revision:
            return {"ok": False, "error": "revision_mismatch", "revision": snapshot.revision}
        # Ranges echoed back from a presentation are transport units; a
        # resolution is emitted as transport units again.
        intent = InteractionIntent(
            document_id=intent.document_id,
            revision=intent.revision,
            type=intent.type,
            item_id=intent.item_id,
            data=convert_offsets(intent.data, snapshot.text, direction="in"),
        )
        try:
            resolution = self.interaction.resolve(snapshot, intent)
        except InteractionError as exc:
            return {"ok": False, "error": str(exc), "revision": snapshot.revision}
        return {
            "ok": True,
            "resolution": convert_offsets(resolution.to_dict(), snapshot.text, direction="out"),
        }

    def presentation_get(self, revision: int | None = None, document_id: str | None = None) -> dict[str, Any]:
        """Project one document's confirmed revision.

        ``document_id`` is explicit for the same reason commits are routed by
        identity: a projection request may return after the UI switched tabs, and
        a same-numbered revision in another Source must never be mistaken for it.
        """
        snapshot = self.store.snapshot(document_id)
        if revision is not None and int(revision) != snapshot.revision:
            return {"ok": False, "error": "revision_mismatch", "revision": snapshot.revision}
        update = self.presentation.build(snapshot)
        # Projection ranges leave the kernel in the consumer's own offset space.
        return {
            "ok": True,
            "presentation": convert_offsets(update.to_dict(), snapshot.text, direction="out"),
        }
