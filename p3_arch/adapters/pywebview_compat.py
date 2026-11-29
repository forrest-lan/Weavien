"""Thin legacy adapter that confines pywebview entry points to one module.

It is dependency-injected and not activated by the P3 WinForms prototype.
Existing pywebview call sites remain untouched until migrated one family at a
time.
"""
from __future__ import annotations


class PyWebViewCompatibilityHost:
    def __init__(self, webview_module, *, title, url, width=1280, height=800,
                 min_size=(800, 600), js_api=None, settings=None):
        self._webview = webview_module
        self._window = webview_module.create_window(
            title, url, width=width, height=height,
            min_size=min_size, js_api=js_api,
        )
        self._settings = settings or {}
        self._closed_callbacks = []
        events = getattr(self._window, "events", None)
        if events is not None and getattr(events, "closed", None) is not None:
            events.closed += self._notify_closed

    def start(self, **kwargs):
        self._webview.settings.update(self._settings)
        self._webview.start(**kwargs)

    def send_message(self, script):
        return self._window.evaluate_js(str(script))

    def subscribe_closed(self, callback):
        self._closed_callbacks.append(callback)
        def unsubscribe():
            if callback in self._closed_callbacks:
                self._closed_callbacks.remove(callback)
        return unsubscribe

    def _notify_closed(self, *args):
        for callback in tuple(self._closed_callbacks):
            callback()

