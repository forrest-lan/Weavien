"""Headless GUI Host for Runtime composition and contract verification only."""
from __future__ import annotations

from ..contracts import HostCapability


class MockGUIHost:
    def __init__(self, *, on_run=None):
        self.on_run = on_run
        self.run_count = 0
        self.close_count = 0
        self.closed = False
        self.title = ""
        self.messages = []

    @property
    def capabilities(self):
        return frozenset({"window.state", "window.title", "web.message", "lifecycle.events"})

    def get_capabilities(self):
        ids = {"window.state", "window.title", "web.message", "lifecycle.events",
               "window.minimize", "window.maximize", "dialog.open", "clipboard.read_text"}
        return tuple(HostCapability(
            capability_id=capability_id,
            version="1.0",
            supported=capability_id in self.capabilities,
            limitations=() if capability_id in self.capabilities else ("not implemented by MockGUIHost",),
        ) for capability_id in sorted(ids))

    def run(self):
        if self.closed:
            raise RuntimeError("MockGUIHost is closed")
        self.run_count += 1
        if self.on_run:
            self.on_run(self)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.close_count += 1

    def request_close(self):
        self.close()

    def set_title(self, value):
        self.title = str(value)

    def send_message(self, kind, payload=None):
        self.messages.append((str(kind), dict(payload or {})))
        return f"mock-{len(self.messages)}"

    def require_capability(self, capability_id):
        if capability_id not in self.capabilities:
            raise NotImplementedError(f"host capability unavailable: {capability_id}")
