"""Resizable native template editor, independent of the main WebView bounds."""
from __future__ import annotations

from hosts.window_appearance import appearance_snapshot

import json
from threading import RLock, Thread
from urllib.parse import urljoin


class TemplateEditorAPI:
    """Only template capabilities are exposed to this secondary WebView."""
    def __init__(self, owner):
        self._owner = owner

    def read_ui_bundle(self, name):
        if name != 'templates' or self._owner.asset_reader is None:
            return {"ok": False, "error": "UI bundle not allowed"}
        return self._owner.asset_reader.read(name)

    def appearance_snapshot(self):
        return appearance_snapshot(self._owner.bridge)

    def initial_state(self):
        return self._owner.initial_state()

    def template_list(self):
        return self._owner.bridge.ai_template_list()

    def template_save(self, data):
        return self._owner.bridge.ai_template_save(data)

    def template_delete(self, template_id):
        return self._owner.bridge.ai_template_delete(template_id)

    def template_dirty_state(self, dirty):
        self._owner.set_dirty_state(dirty)
        return {"ok": True}

    def close_window(self, discard=False):
        return self._owner.request_close(discard=discard)


class TemplateEditorWindow:
    def __init__(self, bridge, app_url, *, create_window=None, editor_url=None, editor_html=None, asset_reader=None):
        self.bridge = bridge
        self.asset_reader = asset_reader
        self.html = editor_html
        self.url = None if editor_html is not None else editor_url or urljoin(app_url, 'template-editor.html')
        self.window = None
        self._create_window = create_window
        self._seed = {"action": "manage"}
        self._ready = False
        self._lock = RLock()
        self._closing_all = False
        self._approved_close = False
        self._dirty = False

    def initial_state(self):
        with self._lock:
            self._ready = True
            return self._seed

    def open(self, seed):
        if not isinstance(seed, dict) or seed.get('action') not in {'new', 'manage'}:
            raise ValueError('invalid template editor request')
        with self._lock:
            existing = self.window
            if existing is None:
                if self._create_window is None:
                    import webview
                    create = webview.create_window
                else:
                    create = self._create_window
                self._seed = seed
                self._ready = False
                self.window = create('Weavien · 提示词模板', url=self.url, html=self.html,
                    width=1000, height=800, min_size=(600, 480), resizable=True,
                    js_api=TemplateEditorAPI(self))
                self.window.events.closing += self._can_close
                self.window.events.closed += self._closed
                return {"ok": True, "native": True}
            ready = self._ready
            if not ready:
                self._seed = seed
        existing.show()
        if ready:
            script = 'window.templateEditorOpen(' + json.dumps(seed, ensure_ascii=True) + ')'
            # pywebview's Edge backend waits for ExecuteScriptAsync to finish
            # even in run_js(). Dispatch from a worker so the main WebView API
            # request never waits on the child WebView.
            if not self._post_js(existing, script):
                accepted = existing.evaluate_js(script)
                if accepted is False:
                    return {"ok": False, "error": "已保留模板窗口中的未保存内容"}
        return {"ok": True, "native": True}

    def _can_close(self):
        with self._lock:
            if self._approved_close or self._closing_all or self.window is None:
                return True
            dirty = self._dirty
            window = self.window
        if not dirty:
            return True
        # Closing events run on the native GUI path. Post the prompt only after
        # returning from the event; synchronous WebView script execution here
        # can deadlock the host while it is shutting down.
        self._post_js(window, 'window.templateEditorRequestClosePrompt?.()')
        return False

    @staticmethod
    def _post_js(window, script, *, show=False):
        try:
            run_js = getattr(window, 'run_js', None)
            if not callable(run_js):
                return False
            def dispatch():
                if show:
                    window.show()
                run_js(script)
            Thread(target=dispatch, name='weavien-template-ui-dispatch', daemon=True).start()
            return True
        except Exception:
            return False

    def set_dirty_state(self, dirty):
        with self._lock:
            self._dirty = bool(dirty)

    def request_close(self, *, discard=False):
        with self._lock:
            if self._dirty and not discard:
                return {"ok": False, "cancelled": True}
            window = self.window
            if window is None:
                return {"ok": True}
            self._approved_close = True
        if window is not None:
            window.destroy()
        return {"ok": True}

    def allow_main_close(self):
        with self._lock:
            if self._closing_all or self.window is None or not self._dirty:
                return True
            window = self.window
        # Keep the host open and bring the dirty editor forward after this
        # closing callback has returned.
        self._post_js(window, 'window.templateEditorNotifyMainClose?.()', show=True)
        return False

    def _closed(self):
        with self._lock:
            self.window = None
            self._ready = False
            self._approved_close = False
            self._dirty = False

    def shutdown(self):
        self._closing_all = True
        if self.window is not None:
            self.window.destroy()
        self._closed()
