"""Three independent mocks and a small end-to-end collaboration harness."""
from __future__ import annotations

from dataclasses import replace
import hashlib
from typing import Any, Callable

from .second_batch_contracts import (
    CapabilityUnavailable, DocumentCapabilities, DocumentConflictError,
    DocumentSnapshot, DocumentUpdate, DocumentVersion, EditorCapabilities,
    EditorChange, ExternalChange, FileIdentity, Selection, SelectionChange,
)


class MockDocumentService:
    def __init__(self, initial: dict[str, str]):
        self._content = dict(initial)
        self._versions = {key: 1 for key in initial}
        self._watchers: dict[str, list[Callable[[ExternalChange], None]]] = {}
        self.updates: list[DocumentUpdate] = []

    def get_capabilities(self):
        return DocumentCapabilities(frozenset({"read", "save", "revision_check", "external_watch"}))

    def _version(self, identity):
        content = self._content[identity.document_id]
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return DocumentVersion(f"{self._versions[identity.document_id]}:{digest}", digest)

    def read(self, identity):
        return DocumentSnapshot(identity, self._content[identity.document_id], self._version(identity))

    def save(self, identity, markdown, expected_version):
        current = self._version(identity)
        if current.token != expected_version.token:
            raise DocumentConflictError(expected_version, current)
        self._content[identity.document_id] = markdown
        self._versions[identity.document_id] += 1
        return self.read(identity)

    def notify_content_update(self, update):
        # Store change metadata only. Do not duplicate the editor's Markdown buffer.
        self.updates.append(update)

    def watch(self, identity, callback):
        listeners = self._watchers.setdefault(identity.document_id, [])
        listeners.append(callback)
        def unsubscribe():
            if callback in listeners: listeners.remove(callback)
        return unsubscribe

    def external_write(self, identity, markdown):
        old = self._version(identity)
        self._content[identity.document_id] = markdown
        self._versions[identity.document_id] += 1
        change = ExternalChange(identity, old, self._version(identity))
        for callback in tuple(self._watchers.get(identity.document_id, ())): callback(change)


class AlternateMockDocumentService(MockDocumentService):
    """Independent implementation with a different backing representation."""
    def __init__(self, initial):
        super().__init__({})
        self._records = {key: {"markdown_bytes": value.encode("utf-8"), "generation": 1}
                         for key, value in initial.items()}
        self._content = None
        self._versions = None

    def _version(self, identity):
        record = self._records[identity.document_id]
        digest = hashlib.sha256(record["markdown_bytes"]).hexdigest()
        return DocumentVersion(f"{record['generation']}:{digest}", digest)

    def read(self, identity):
        record = self._records[identity.document_id]
        return DocumentSnapshot(identity, record["markdown_bytes"].decode("utf-8"), self._version(identity))

    def save(self, identity, markdown, expected_version):
        current = self._version(identity)
        if current.token != expected_version.token: raise DocumentConflictError(expected_version, current)
        record = self._records[identity.document_id]
        record["markdown_bytes"] = markdown.encode("utf-8")
        record["generation"] += 1
        return self.read(identity)

    def external_write(self, identity, markdown):
        old = self._version(identity)
        record = self._records[identity.document_id]
        record["markdown_bytes"] = markdown.encode("utf-8")
        record["generation"] += 1
        change = ExternalChange(identity, old, self._version(identity))
        for callback in tuple(self._watchers.get(identity.document_id, ())): callback(change)


class MockEditor:
    def __init__(self, *, selection=True, transactions=True):
        self._selection_enabled = selection
        self._transactions_enabled = transactions
        names = {"mount", "unmount", "get_content", "focus", "content_change"}
        if selection: names.update({"selection.read", "selection.write", "selection.change"})
        if transactions: names.add("transaction.apply")
        self._capabilities = EditorCapabilities(frozenset(names), {"selection_unit": "utf16-code-unit"})
        self.content = ""
        self.selection = Selection(0, 0)
        self.session_id = "mock-editor-session"
        self.revision = 0
        self.mounted = False
        self.focused = False
        self._content_listeners = []
        self._selection_listeners = []

    def mount(self, surface_ref, initial_content):
        self.surface_ref, self.content, self.mounted = surface_ref, initial_content, True
        self.revision += 1

    def unmount(self): self.mounted, self.focused = False, False
    def get_content(self): return self.content
    def focus(self): self.focused = True
    def get_capabilities(self): return self._capabilities

    def on_content_change(self, callback):
        self._content_listeners.append(callback)
        return lambda: self._content_listeners.remove(callback) if callback in self._content_listeners else None

    def user_edit(self, markdown):
        if not self.mounted: raise RuntimeError("editor is not mounted")
        self.content = markdown; self.revision += 1
        event = EditorChange(self.session_id, str(self.revision), True)
        for callback in tuple(self._content_listeners): callback(event)

    def get_selection(self):
        if not self._selection_enabled: raise CapabilityUnavailable("selection.read")
        return self.selection

    def set_selection(self, selection):
        if not self._selection_enabled: raise CapabilityUnavailable("selection.write")
        self.selection = selection
        event = SelectionChange(self.session_id, selection)
        for callback in tuple(self._selection_listeners): callback(event)

    def on_selection_change(self, callback):
        if not self._selection_enabled: raise CapabilityUnavailable("selection.change")
        self._selection_listeners.append(callback)
        return lambda: self._selection_listeners.remove(callback) if callback in self._selection_listeners else None

    def apply_transaction(self, operation):
        if not self._transactions_enabled: raise CapabilityUnavailable("transaction.apply")
        if operation.get("type") != "replace_all": raise CapabilityUnavailable("transaction.operation")
        self.user_edit(str(operation.get("markdown", "")))
        return str(self.revision)


class MockGUIHost:
    def __init__(self, capabilities=None):
        self._capabilities = frozenset({
            "document.open", "document.save", "window.title", "window.save_status",
            "dialog.open", "clipboard.read_text",
        } if capabilities is None else capabilities)
        self.status = None
        self.title = None
        self.unavailable = []
        self.external_changes = []
        self.feature_availability = {}

    def get_capabilities(self):
        from .second_batch_contracts import GUIHostCapabilities
        return GUIHostCapabilities(self._capabilities)

    def present_document(self, title, dirty): self.title, self.status = title, ("dirty" if dirty else "saved")
    def report_unavailable(self, capability): self.unavailable.append(capability)
    def report_external_change(self, conflicted): self.external_changes.append(conflicted)
    def set_feature_available(self, feature, available): self.feature_availability[feature] = bool(available)


class DocumentEditorCoordinator:
    """Test integration path: host command -> Document -> Editor -> save."""
    def __init__(self, document_service, editor, host):
        self.documents, self.editor, self.host = document_service, editor, host
        self.identity = None
        self._expected_version = None
        self._dirty = False
        self._unsub_editor = None
        self._unsub_document = None

    def open(self, identity, surface_ref="mock://editor-surface"):
        snapshot = self.documents.read(identity)
        self.identity, self._expected_version = identity, snapshot.version
        self._dirty = False
        self.editor.mount(surface_ref, snapshot.markdown)
        if self._unsub_editor: self._unsub_editor()
        if self._unsub_document: self._unsub_document()
        self._unsub_editor = self.editor.on_content_change(self._on_editor_change)
        caps = self.editor.get_capabilities()
        self.host.set_feature_available("selection", caps.supports("selection.read"))
        self.host.set_feature_available("transaction", caps.supports("transaction.apply"))
        if self.documents.get_capabilities().supports("external_watch"):
            self._unsub_document = self.documents.watch(identity, self._on_external_change)
        self.host.present_document(identity.display_name, False)

    def _on_editor_change(self, event):
        self._dirty = event.dirty
        self.documents.notify_content_update(DocumentUpdate(
            self.identity, event.session_id, event.revision, event.dirty
        ))
        self.host.present_document(self.identity.display_name, event.dirty)

    def save(self):
        if not self.host.get_capabilities().supports("document.save"):
            self.host.report_unavailable("document.save")
            raise CapabilityUnavailable("document.save")
        snapshot = self.documents.save(self.identity, self.editor.get_content(), self._expected_version)
        self._expected_version, self._dirty = snapshot.version, False
        self.host.present_document(self.identity.display_name, False)

    def request_selection(self):
        if not self.editor.get_capabilities().supports("selection.read"):
            self.host.report_unavailable("selection.read")
            raise CapabilityUnavailable("selection.read")
        return self.editor.get_selection()

    def request_transaction(self, operation):
        if not self.editor.get_capabilities().supports("transaction.apply"):
            self.host.report_unavailable("transaction.apply")
            raise CapabilityUnavailable("transaction.apply")
        return self.editor.apply_transaction(operation)

    def request_clipboard(self):
        if not self.host.get_capabilities().supports("clipboard.read_text"):
            self.host.report_unavailable("clipboard.read_text")
            raise CapabilityUnavailable("clipboard.read_text")
        return "mock clipboard data"

    def _on_external_change(self, event):
        conflicted = self._dirty
        self.host.report_external_change(conflicted)
        if not conflicted:
            snapshot = self.documents.read(self.identity)
            self.editor.unmount()
            self.editor.mount("mock://editor-surface", snapshot.markdown)
            self._expected_version = snapshot.version
            self.host.present_document(self.identity.display_name, False)

    def close(self):
        if self._unsub_editor: self._unsub_editor(); self._unsub_editor = None
        if self._unsub_document: self._unsub_document(); self._unsub_document = None
        if self.editor.mounted: self.editor.unmount()

