"""WinForms/WebView2 child windows for the existing template window services.

The services in template_editor_window.py and daily_template_window.py remain
the owners of their existing page APIs and business behavior. This module only
provides the small pywebview-shaped window surface those services already use.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hosts.p3_3_diagnostics import emit


_TEMPLATE_EDITOR_API = frozenset({
    "read_ui_bundle", "appearance_snapshot", "initial_state", "template_list",
    "template_save", "template_delete", "template_dirty_state", "close_window",
})
_DAILY_TEMPLATE_API = frozenset({
    "appearance_snapshot", "initial_state", "manager_state", "template_list",
    "template_read", "template_save", "template_delete", "template_set_default",
    "template_apply", "daily_template_open_in_editor", "daily_template_editor_status",
    "close_window",
})


def _api_script(methods):
    names = json.dumps(sorted(methods), ensure_ascii=True)
    return r"""(() => {
  if (globalThis.__weavienAuxApiReady) return;
  globalThis.__weavienAuxApiReady = true;
  const allowed = new Set(__METHODS__);
  const pending = new Map();
  let seq = 0;
  const api = Object.create(null);
  for (const name of allowed) {
    Object.defineProperty(api, name, { enumerable: true, value: (...args) => new Promise((resolve, reject) => {
      const nonce = globalThis.crypto?.randomUUID
        ? globalThis.crypto.randomUUID()
        : Math.random().toString(36).slice(2);
      const request_id = `aux-${Date.now().toString(36)}-${(++seq).toString(36)}-${nonce}`;
      const timer = setTimeout(() => { pending.delete(request_id); reject(new Error("host_timeout")); }, 30000);
      pending.set(request_id, { resolve, reject, timer });
      try { chrome.webview.postMessage({ version: "1.0", type: "aux.api.request", request_id, name, args }); }
      catch (error) { clearTimeout(timer); pending.delete(request_id); reject(error); }
    }) });
  }
  globalThis.pywebview = { api };
  chrome.webview.addEventListener("message", event => {
    const message = event.data;
    if (!message || message.version !== "1.0" || message.type !== "aux.api.response") return;
    const item = pending.get(message.ref_request_id);
    if (!item) return;
    clearTimeout(item.timer); pending.delete(message.ref_request_id);
    if (message.error) item.reject(new Error(String(message.error)));
    else item.resolve(message.result);
  });
  const dispatchReady = () => {
    if (globalThis.__weavienAuxReadyEventSent) return;
    globalThis.__weavienAuxReadyEventSent = true;
    window.dispatchEvent(new Event("pywebviewready"));
  };
  // Dispatch only after inline page handlers have registered. In particular,
  // NavigateToString pages can reach "interactive" before their trailing
  // inline script runs, so a zero-delay timer can still race that script.
  if (document.readyState === "complete") {
    setTimeout(dispatchReady, 0);
  } else {
    window.addEventListener("load", dispatchReady, { once: true });
  }
})();""".replace("__METHODS__", names)


class _EventSlot:
    def __init__(self):
        self._callbacks = []

    def __iadd__(self, callback):
        if callable(callback) and callback not in self._callbacks:
            self._callbacks.append(callback)
        return self

    def __isub__(self, callback):
        if callback in self._callbacks:
            self._callbacks.remove(callback)
        return self

    def emit(self, *args):
        return tuple(callback(*args) for callback in tuple(self._callbacks))

    def clear(self):
        self._callbacks.clear()


class _WindowEvents:
    def __init__(self):
        self.closing = _EventSlot()
        self.closed = _EventSlot()


class WinFormsAuxiliaryWindow:
    def __init__(self, owner, dispatcher, *, title, url, html, width, height,
                 min_size, resizable, js_api, profile_name):
        from System.Windows.Forms import (AutoScaleMode, Form, FormBorderStyle,
                                          FormStartPosition, Panel, DockStyle)
        from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2

        self._owner = owner
        self._dispatcher = dispatcher
        self._js_api = js_api
        self._allowed = (_TEMPLATE_EDITOR_API if type(js_api).__name__ == "TemplateEditorAPI"
                         else _DAILY_TEMPLATE_API)
        self._closed = False
        self._ready = False
        self._lock = threading.RLock()
        self._workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="weavien-aux-api")
        self.events = _WindowEvents()

        self.form = Form()
        self.form.Text = str(title)
        self.form.StartPosition = FormStartPosition.CenterParent
        self.form.FormBorderStyle = FormBorderStyle.Sizable if resizable else FormBorderStyle.FixedDialog
        self.form.MinimizeBox = True
        self.form.MaximizeBox = bool(resizable)
        self.form.AutoScaleMode = AutoScaleMode.Dpi
        self.form.ClientSize = __import__("System.Drawing", fromlist=["Size"]).Size(int(width), int(height))
        if min_size:
            self.form.MinimumSize = __import__("System.Drawing", fromlist=["Size"]).Size(
                int(min_size[0]), int(min_size[1]))
        self.view = WebView2()
        self.view.Dock = DockStyle.Fill
        props = CoreWebView2CreationProperties()
        profile_root = os.environ.get("WEAVIEN_P3_3_WEBVIEW2_USER_DATA")
        if profile_root:
            # WebView2 controls owned by one app instance share that instance's
            # isolated profile; separate app/test instances use distinct roots.
            props.UserDataFolder = str(Path(profile_root).resolve())
        browser_args = os.environ.get("WEAVIEN_P3_3_WEBVIEW2_BROWSER_ARGS", "").strip()
        if browser_args:
            props.AdditionalBrowserArguments = browser_args
        self.view.CreationProperties = props
        self.form.Controls.Add(self.view)
        self.form.FormClosing += self._on_closing
        self.form.FormClosed += self._on_closed
        self.view.CoreWebView2InitializationCompleted += self._on_initialized
        self.view.EnsureCoreWebView2Async(None)
        self.url = str(url or "")
        self.html = html
        self._api_script = _api_script(self._allowed)
        self._show_owned()
        emit("aux_window", "create", "created", result="webview_initializing",
             phase=profile_name)

    def _show_owned(self):
        if self.form.IsDisposed:
            return
        self.form.Owner = self._owner
        if not self.form.Visible:
            self.form.Show(self._owner)
        else:
            self.form.Show()
        self.form.Activate()

    def show(self):
        self._dispatcher.invoke(self._show_owned, timeout=15, operation="aux_window.show")

    def run_js(self, script):
        script = str(script)
        def execute():
            if self._closed or self.view.CoreWebView2 is None:
                return False
            self.view.CoreWebView2.ExecuteScriptAsync(script)
            return True
        try:
            return self._dispatcher.invoke(execute, timeout=10, operation="aux_window.execute_script")
        except Exception:
            return False

    def evaluate_js(self, script):
        # Existing callers use this only as a fallback when run_js is absent.
        return self.run_js(script)

    def destroy(self):
        def close():
            if not self.form.IsDisposed:
                self.form.Close()
        try:
            self._dispatcher.invoke(close, timeout=15, operation="aux_window.close")
        except Exception:
            if not self.form.IsDisposed:
                self.form.BeginInvoke(__import__("System", fromlist=["Action"]).Action(close))

    def _on_initialized(self, sender, args):
        if self._closed:
            return
        if not args.IsSuccess:
            emit("aux_window", "webview_initialize", "failed", result="initialization_error",
                 exception=args.InitializationException, include_stack=True)
            self.form.Text = f"{self.form.Text} — WebView2 初始化失败"
            return
        from System import Action, String
        from System.Threading.Tasks import Task, TaskScheduler
        core = self.view.CoreWebView2
        self._core = core
        core.WebMessageReceived += self._on_message
        registration = core.AddScriptToExecuteOnDocumentCreatedAsync(self._api_script)

        def registered(task):
            if task.IsCanceled or task.IsFaulted:
                emit("aux_window", "api_register", "failed", result="registration_error")
                return
            try:
                if self.html is not None:
                    core.NavigateToString(str(self.html))
                elif self.url:
                    core.Navigate(self.url)
                self._ready = True
                emit("aux_window", "navigate", "started", result="requested")
            except Exception as error:
                emit("aux_window", "navigate", "failed", result="exception", exception=error,
                     include_stack=True)
        registration.ContinueWith(Action[Task[String]](registered),
                                  TaskScheduler.FromCurrentSynchronizationContext())

    def _on_message(self, sender, event_args):
        if self._closed:
            return
        try:
            message = json.loads(str(event_args.WebMessageAsJson))
        except Exception:
            return
        if (not isinstance(message, dict) or message.get("version") != "1.0"
                or message.get("type") != "aux.api.request"):
            return
        request_id = str(message.get("request_id") or "")[:128]
        name = message.get("name")
        args = message.get("args")
        if not request_id or name not in self._allowed or not isinstance(args, list) or len(args) > 16:
            self._reply(request_id, error="invalid_aux_request")
            return
        method = getattr(self._js_api, name, None)
        if not callable(method):
            self._reply(request_id, error="aux_capability_unavailable")
            return
        self._workers.submit(self._invoke_api, request_id, method, args)

    def _invoke_api(self, request_id, method, args):
        try:
            result = method(*args)
            self._reply(request_id, result=result)
        except Exception as error:
            emit("aux_window", "api_call", "failed", request_id=request_id,
                 result="api_error", exception=error)
            self._reply(request_id, error="aux_api_error")

    def _reply(self, request_id, *, result=None, error=None):
        if self._closed or not request_id:
            return
        message = {"version": "1.0", "type": "aux.api.response",
                   "ref_request_id": request_id}
        if error:
            message["error"] = str(error)[:96]
        else:
            message["result"] = result
        payload = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        def post():
            if not self._closed and self.view.CoreWebView2 is not None:
                self.view.CoreWebView2.PostWebMessageAsJson(payload)
        try:
            self._dispatcher.invoke(post, timeout=10, operation="aux_window.reply")
        except Exception:
            pass

    def _on_closing(self, sender, args):
        try:
            results = self.events.closing.emit()
            if any(result is False for result in results):
                args.Cancel = True
        except Exception:
            args.Cancel = True

    def _on_closed(self, sender, args):
        if self._closed:
            return
        self._closed = True
        try:
            if getattr(self, "_core", None) is not None:
                self._core.WebMessageReceived -= self._on_message
            self.view.Dispose()
        except Exception:
            pass
        self._workers.shutdown(wait=False, cancel_futures=True)
        self.events.closed.emit()
        self.events.closing.clear()
        self.events.closed.clear()
        emit("aux_window", "close", "closed", result="disposed")


class WinFormsAuxiliaryWindowFactory:
    """Adapter for the existing template window services' create_window hook."""
    def __init__(self, owner, dispatcher):
        self.owner = owner
        self.dispatcher = dispatcher

    def __call__(self, title, *, url=None, html=None, width=900, height=700,
                 min_size=(600, 480), resizable=True, js_api=None, **_unused):
        if js_api is None:
            raise ValueError("an explicit auxiliary-window API is required")
        name = "template-editor" if type(js_api).__name__ == "TemplateEditorAPI" else "daily-template-manager"
        return self.dispatcher.invoke(
            lambda: WinFormsAuxiliaryWindow(
                self.owner, self.dispatcher, title=title, url=url, html=html,
                width=width, height=height, min_size=min_size, resizable=resizable,
                js_api=js_api, profile_name=name,
            ), timeout=30, operation=f"aux_window.create.{name}")
