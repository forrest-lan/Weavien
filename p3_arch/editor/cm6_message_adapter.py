"""CM6-facing command adapter; CM6 remains authoritative for editor state."""
from __future__ import annotations


class CM6MessageAdapter:
    """Translate the editor contract to explicit browser-host messages.

    This prototype does not read or persist documents and does not emulate CM6
    selection, viewport, transactions, or cursor state.
    """
    def __init__(self, web_runtime):
        self._runtime = web_runtime
        self._subscriptions = []

    def set_document(self, markdown): return self._command("setDocument", {"markdown": markdown})
    def get_document(self): return self._command("getDocument", {})
    def get_selection(self): return self._command("getSelection", {})
    def replace_selection(self, text): return self._command("replaceSelection", {"text": text})
    def insert_content(self, text): return self._command("insertContent", {"text": text})
    def focus(self): return self._command("focus", {})
    def get_editor_state(self): return self._command("getEditorState", {})

    def subscribe(self, callback):
        unsubscribe = self._runtime.subscribe("editor.state", callback)
        self._subscriptions.append(unsubscribe)
        return unsubscribe

    def dispose(self):
        for unsubscribe in self._subscriptions:
            unsubscribe()
        self._subscriptions.clear()

    def _command(self, command, payload):
        return self._runtime.send_message("editor.command", {"command": command, **payload})

