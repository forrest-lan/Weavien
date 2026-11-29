"""Stage-2 WinForms + WebView2 host. Stage-1 source is imported unchanged."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import clr

from native_titlebar_stage1 import (
    Application,
    Color,
    DockStyle,
    Form,
    AnchorStyles,
    Label,
    Panel,
    Point,
    PrototypeForm,
    Size,
)

import webview
from p2_2_gui_host_api import (
    ClipboardService, DialogService, HostMessage, LifecycleService,
    MenuService, PythonServiceProcess, WebRuntimeService, WindowService,
)
from hosts.p3_3_diagnostics import emit


class P22HostCoordinator:
    """Connect the standalone Python process to the GUI capabilities on the STA thread."""
    def __init__(self, form, bridge, service_process=None, owns_service=True):
        from System import Action
        self.form, self.bridge = form, bridge
        self._ui_lock = threading.Lock()
        self._ui_pending = []
        form.HandleCreated += self._flush_pending_ui
        self.window = WindowService(form.adapter)
        self.menu = MenuService(form.titlebar)
        self.dialogs = DialogService(__import__("System.Windows.Forms", fromlist=["*" ]), form)
        self.clipboard = ClipboardService(__import__("System.Windows.Forms", fromlist=["*" ]))
        self.lifecycle = LifecycleService()
        self.web_runtime = WebRuntimeService(bridge)
        from p3_arch.adapters.winforms_p22 import P22WinFormsServices, P22WinFormsServiceSet
        self.host_services = P22WinFormsServices(
            window=self.window, menu=self.menu, dialogs=self.dialogs,
            clipboard=self.clipboard, web_runtime=self.web_runtime, lifecycle=self.lifecycle,
        )
        self.contract_services = P22WinFormsServiceSet(
            window=self.window, menu=self.menu, dialogs=self.dialogs,
            clipboard=self.clipboard, web_runtime=self.web_runtime, lifecycle=self.lifecycle,
        )
        form.web_runtime = self.web_runtime
        form.FormClosing += lambda sender, args: self.lifecycle.notify_closing()
        self._action = Action
        self._owns_service = bool(owns_service)
        self.service = service_process or PythonServiceProcess(
            sys.executable, Path(__file__).with_name("p2_2_python_service.py"), self._from_python
        )

    def send(self, kind, payload=None, request_id=None):
        try:
            message = HostMessage.create(kind, payload, request_id)
            return self.service.send(kind, payload, message.request_id)
        except Exception as exc:
            self._to_ui(lambda: self.bridge.send("python.host.error", {"message": str(exc)[:160]}))
            return None

    def _to_ui(self, callback):
        if self.form.IsDisposed:
            return
        with self._ui_lock:
            if not self.form.IsHandleCreated:
                self._ui_pending.append(callback)
                return
        try:
            if self.form.InvokeRequired:
                self.form.BeginInvoke(self._action(callback))
            else:
                callback()
        except Exception:
            with self._ui_lock:
                if not self.form.IsDisposed and not self.form.IsHandleCreated:
                    self._ui_pending.append(callback)

    def _flush_pending_ui(self, sender, args):
        if self.form.IsDisposed or not self.form.IsHandleCreated:
            return
        with self._ui_lock:
            pending, self._ui_pending = self._ui_pending, []
        for callback in pending:
            try:
                callback()
            except Exception as exc:
                self._error("", "internal", str(exc))

    def _from_python(self, raw):
        # stdout reader thread never touches WinForms or WebView2 controls.
        self._to_ui(lambda: self._handle(raw))

    def _handle(self, raw):
        if self.form.IsDisposed:
            return
        try:
            message = HostMessage.parse(raw)
            kind, payload = message.type, message.payload
            self.web_runtime.publish(kind, raw)
            if kind == "host.ready":
                descriptors = self.host_services.get_capabilities()
                supported = [item.capability_id for item in descriptors if item.supported]
                self.bridge.send("python.host.ready", {"capabilities": [
                    {"capability_id": item.capability_id, "version": item.version,
                     "supported": item.supported, "limitations": list(item.limitations)}
                    for item in descriptors
                ]})
                self.send("host.ready", {"capabilities": supported})
                self.send("window.state", {"state": str(self.window.getState())})
            elif kind == "window.command":
                action = payload.get("action")
                if action == "setTitle": self.window.setTitle(payload.get("title", "Weavien P2.2"))
                elif action == "minimize": self.window.minimize()
                elif action == "maximize": self.window.maximize()
                elif action == "restore": self.window.restore()
                elif action == "close": self.window.close()
                else: self._error(message.request_id, "unsupported", "unsupported window command")
            elif kind == "menu.update":
                self.menu.updateMenuState(str(payload.get("key", "file")), str(payload.get("text", "")), payload.get("enabled", True))
                self.bridge.send("python.menu.updated", {"key": payload.get("key"), "result": "applied"})
            elif kind == "dialog.request":
                if payload.get("kind") != "openFile":
                    self._error(message.request_id, "unsupported", "only openFile is enabled in the prototype")
                    return
                selected = self.dialogs.openFile(payload.get("filter"))
                self.send("dialog.result", {"ref_request_id": message.request_id, "path": selected, "cancelled": selected is None})
            elif kind == "clipboard.request":
                operation = payload.get("operation")
                result = self.clipboard.readText() if operation == "readText" else None
                if operation == "writeText": self.clipboard.writeText(payload.get("text", "")); result = True
                if operation not in {"readText", "writeText"}:
                    self._error(message.request_id, "unsupported", "unsupported clipboard operation")
                    return
                self.send("clipboard.result", {"ref_request_id": message.request_id, "result": result})
            elif kind == "clipboard.completed":
                self.bridge.send("python.clipboard.result", payload)
            elif kind == "host.ping":
                self.send("host.pong", {"ref_request_id": message.request_id, "result": "ok"})
                self.bridge.send("python.host.pong", {"ref_request_id": message.request_id, "result": "ok"})
            elif kind == "business.result":
                self.bridge.send("python.business.result", payload)
            elif kind == "host.error":
                self.bridge.send("python.host.error", {"code": payload.get("code", "internal"), "message": payload.get("message", "Python host error")})
            elif kind == "host.command.received":
                self.bridge.send("python.command.received", payload)
            elif kind == "document.result":
                self.bridge.send("python.document.result", payload)
            else:
                self._error(message.request_id, "unsupported", f"unsupported Python message: {kind}")
        except Exception as exc:
            self._error(str(raw.get("request_id", "")), "internal", str(exc))

    def _error(self, request_id, code, message):
        emit("python_host", "message", "failed", request_id=request_id, result=code)
        self.send("host.error", {"ref_request_id": request_id, "code": code, "message": str(message)[:160]})
        self.bridge.send("python.host.error", {"code": code, "message": str(message)[:160]})

    def dispose(self):
        try:
            self.form.HandleCreated -= self._flush_pending_ui
        except Exception:
            pass
        with self._ui_lock:
            self._ui_pending.clear()
        if self._owns_service:
            self.service.dispose()
        self.lifecycle.dispose()


def _load_webview2_assemblies():
    lib = Path(webview.__file__).resolve().parent / "lib"
    clr.AddReference(str(lib / "Microsoft.Web.WebView2.Core.dll"))
    clr.AddReference(str(lib / "Microsoft.Web.WebView2.WinForms.dll"))
    for runtime_dir in (lib / "runtimes" / "win-x64" / "native",):
        os.environ["PATH"] = str(runtime_dir) + os.pathsep + os.environ.get("PATH", "")
    from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2

    return CoreWebView2CreationProperties, WebView2


CoreWebView2CreationProperties, WebView2 = _load_webview2_assemblies()


class Stage2WebViewBridge:
    """Versioned message transport between WinForms and WebView2."""

    VERSION = "1.0"
    MAX_PENDING = 256

    def __init__(self, form: Form, view: WebView2, page_path: Path):
        self.form = form
        self.view = view
        self.page_path = page_path.resolve()
        self.frontend_ready = False
        self._ever_frontend_ready = False
        self._navigation_active = False
        self.closed = False
        self._pending = []
        self._unacked = {}
        self._seen_requests = {}
        self._init_error = None
        self._core = None

        self.view.CoreWebView2InitializationCompleted += self._on_initialized
        self.view.NavigationStarting += self._on_navigation_starting
        self.view.NavigationCompleted += self._on_navigation_completed
        emit("webview2", "initialize", "requested", result="pending")
        self.view.EnsureCoreWebView2Async(None)

    def send(self, message_type, payload=None):
        if self.closed:
            return None
        message = {
            "version": self.VERSION,
            "type": str(message_type),
            "request_id": f"host-{uuid.uuid4().hex}",
            "payload": payload or {},
        }
        if not self.frontend_ready or self.view.CoreWebView2 is None:
            if len(self._pending) >= self.MAX_PENDING:
                self._show_error("WebView2 尚未就绪，待发送消息已达上限；请刷新页面后重试。")
                return None
            self._pending.append(message)
        else:
            self._post(message, require_ack=message_type != "host.ack")
        return message["request_id"]

    def _post(self, message, require_ack=True):
        if self.closed or self.view.CoreWebView2 is None:
            return
        try:
            if require_ack:
                if len(self._unacked) >= self.MAX_PENDING:
                    self._show_error("等待页面确认的消息已达上限；请刷新页面后重试。")
                    return
                self._unacked[message["request_id"]] = message
            self.view.CoreWebView2.PostWebMessageAsJson(json.dumps(message, ensure_ascii=False))
        except Exception as exc:
            self.form.titlebar.set_status("WebView2 消息发送失败")
            self._show_error(f"发送宿主消息失败：{exc}")

    def _send_ack(self, request_id):
        self.send("host.ack", {"ref_request_id": request_id})

    def _on_initialized(self, sender, args):
        if self.closed:
            return
        if not args.IsSuccess:
            detail = str(args.InitializationException or "Unknown WebView2 initialization error")
            self._init_error = detail
            emit("webview2", "initialize", "failed", result="exception",
                 exception=args.InitializationException, include_stack=True)
            self._show_error(f"WebView2 initialization failed. Confirm the WebView2 Runtime is installed: {detail}")
            return
        try:
            core = self.view.CoreWebView2
            self._core = core
            emit("webview2", "initialize", "completed", result="ready")
            core.WebMessageReceived += self._on_web_message
            core.ProcessFailed += self._on_process_failed
            core.Settings.AreDefaultContextMenusEnabled = True
            app_url = str(getattr(self.form.runtime, "weavien_app_url", "") or "").strip()
            uri = app_url or self.page_path.as_uri()

            compat_script = getattr(self.form.runtime, "native_shell_compat_script", None)
            if compat_script:
                # Register before navigation without blocking the WebView2 STA.
                # Waiting synchronously here can prevent the task completion and
                # subsequent Navigate call from running on this same UI thread.
                from System import Action, String
                from System.Threading.Tasks import Task, TaskScheduler
                registration = core.AddScriptToExecuteOnDocumentCreatedAsync(str(compat_script))

                def registered(task):
                    if task.IsCanceled or task.IsFaulted:
                        error = str(task.Exception or "document-created script registration failed")
                        self._init_error = error
                        self._show_error(f"NativeShellAPI initialization failed: {error}")
                        return
                    self._navigate(uri)

                registration.ContinueWith(
                    Action[Task[String]](registered),
                    TaskScheduler.FromCurrentSynchronizationContext(),
                )
            else:
                self._navigate(uri)
        except Exception as exc:
            self._init_error = str(exc)
            emit("webview2", "initialize", "failed", result="exception",
                 exception=exc, include_stack=True)
            self._show_error(f"Weavien page initialization failed: {exc}")

    def _navigate(self, uri):
        if self.closed or self._core is None:
            return
        try:
            emit("webview2", "navigate", "started", result="requested")
            self._core.Navigate(str(uri))
        except Exception as exc:
            self._init_error = str(exc)
            emit("webview2", "navigate", "failed", result="exception",
                 exception=exc, include_stack=True)
            self._show_error(f"Weavien page navigation failed: {exc}")

    def _on_navigation_starting(self, sender, args):
        if not self.closed:
            emit("webview2", "navigation", "started", result="loading")
            self.frontend_ready = False
            # Keep commands queued before the initial navigation: the native
            # title bar is interactive while WebView2 is still starting. Later
            # navigations replace a live page generation, so its old requests
            # must not be replayed into the replacement page.
            if self._ever_frontend_ready and not self._navigation_active:
                self._unacked.clear()
                self._pending.clear()
            self._navigation_active = True

    def _on_navigation_completed(self, sender, args):
        emit("webview2", "navigation", "completed" if args.IsSuccess else "failed",
             result="success" if args.IsSuccess else str(args.WebErrorStatus),
             navigation_status=str(args.WebErrorStatus))
        if self.closed or self._init_error:
            return
        if not args.IsSuccess:
            self._show_error(f"页面加载失败（WebErrorStatus={args.WebErrorStatus}）。")

    def _on_process_failed(self, sender, args):
        if not self.closed:
            emit("webview2", "process_failed", "failed", result="renderer_failure")
            self.frontend_ready = False
            self._show_error("WebView2 渲染进程异常退出。请关闭并重新启动 Weavien。")

    def _on_web_message(self, sender, args):
        if self.closed:
            return
        try:
            message = json.loads(str(args.WebMessageAsJson))
        except Exception:
            self._show_error("收到格式错误的前端消息。")
            return
        # Preserve the existing frontend unsaved-changes close handshake.
        # This exact legacy envelope is reserved by window_chrome.js.
        if (isinstance(message, list) and len(message) == 3
                and message[0] == "pywebviewEventHandler"
                and message[2] == "weavien-native-close"):
            approve_close = getattr(self.form, "weavien_accept_close", None)
            if callable(approve_close):
                approve_close()
            return
        if not isinstance(message, dict) or message.get("version") != self.VERSION:
            self._show_error("收到不支持的前端消息协议。")
            return
        request_id = message.get("request_id")
        message_type = message.get("type")
        payload = message.get("payload")
        if not isinstance(request_id, str) or not isinstance(message_type, str) or not isinstance(payload, dict):
            self._show_error("前端消息缺少 request_id、type 或 payload。")
            return

        if message_type == "host.ack":
            reference = payload.get("ref_request_id")
            if isinstance(reference, str):
                self._unacked.pop(reference, None)
            return

        duplicate = request_id in self._seen_requests
        if not duplicate:
            self._seen_requests[request_id] = None
            if len(self._seen_requests) > 512:
                self._seen_requests.pop(next(iter(self._seen_requests)))
            if message_type == "frontend.ready":
                self._on_frontend_ready()
            elif message_type == "document.save_status":
                status = payload.get("status")
                if isinstance(status, str):
                    self.form.adapter.setSaveStatus(status)
            elif message_type == "document.title":
                title = payload.get("title")
                if isinstance(title, str):
                    self.form.adapter.setTitle(title)
            elif message_type == "ui.button.clicked":
                self._send_event_result(request_id, message_type, "button event recorded")
            elif message_type == "ui.input.changed":
                self._send_event_result(request_id, message_type, "input metadata recorded")
            elif message_type == "ui.keyboard.event":
                self._send_event_result(request_id, message_type, "sanitized key metadata recorded")
            elif message_type == "host.ping":
                self.send("host.pong", {"ref_request_id": request_id, "result": "ok"})
            elif message_type == "python.business.request":
                if getattr(self.form, "python_host", None) is not None:
                    self.form.python_host.send("business.request", payload, request_id=request_id)
                    self._send_event_result(request_id, message_type, "forwarded to Python service")
                else:
                    self._send_event_result(request_id, message_type, "Python service unavailable")
            elif message_type == "python.clipboard.request":
                if getattr(self.form, "python_host", None) is not None:
                    self.form.python_host.send("clipboard.request", payload, request_id=request_id)
                    self._send_event_result(request_id, message_type, "forwarded to Python service")
            elif message_type in {"document.open", "document.commit", "document.save", "document.snapshot", "document.reload"}:
                if getattr(self.form, "python_host", None) is not None:
                    self.form.python_host.send(message_type, payload, request_id=request_id)
                    self._send_event_result(request_id, message_type, "forwarded to Document Service")
                else:
                    self._send_event_result(request_id, message_type, "Document Service unavailable")
            elif message_type == "host.pong":
                pass
            elif message_type == "ai.entry.result":
                # Outcome contains visibility and timing only; no AI prompt or
                # document content crosses into host diagnostics.
                pass
            else:
                self._show_error(f"未知前端消息类型：{message_type}")
                self._send_event_result(request_id, message_type, "rejected: unsupported type")
            if message_type in {"document.title", "document.save_status", "frontend.ready"}:
                self._send_event_result(request_id, message_type, "processed")
        self._send_ack(request_id)

    def _send_event_result(self, request_id, message_type, result):
        self.send("host.event.result", {"ref_request_id": request_id,
                                        "source_type": message_type, "result": result})

    def _on_frontend_ready(self):
        self.frontend_ready = True
        self._ever_frontend_ready = True
        self._navigation_active = False
        if getattr(self.form, "python_host", None) is not None:
            self.form.python_host.lifecycle.notify_ready()
        self.form.titlebar.set_status("")
        runtime = getattr(self.form, "runtime", None)
        if runtime is not None:
            descriptors = runtime.gui_host.get_capabilities()
            self.send("host.capabilities", {"capabilities": [
                {"capability_id": item.capability_id, "version": item.version,
                 "supported": item.supported, "limitations": list(item.limitations)}
                for item in descriptors
            ]})
        queued, self._pending = self._pending, []
        for message in queued:
            self._post(message)
        # Re-deliver unacknowledged messages after a page reload/reconnection.
        queued_ids = {message["request_id"] for message in queued}
        for request_id, message in tuple(self._unacked.items()):
            if request_id not in queued_ids:
                self._post(message)
        self.send("window.state", {"state": str(self.form.adapter.getWindowState())})
        self.send("host.ping", {"sent_at": datetime.now().astimezone().isoformat(timespec="milliseconds")})

    def _show_error(self, text):
        if hasattr(self.form, "error_label"):
            self.form.error_label.Text = str(text)
            self.form.error_panel.Visible = True
            self.form.error_panel.BringToFront()
            self.form.titlebar.BringToFront()

    def dispose(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.view.CoreWebView2InitializationCompleted -= self._on_initialized
            self.view.NavigationStarting -= self._on_navigation_starting
            self.view.NavigationCompleted -= self._on_navigation_completed
            if self._core is not None:
                self._core.WebMessageReceived -= self._on_web_message
                self._core.ProcessFailed -= self._on_process_failed
        except Exception:
            pass
        self._pending.clear()
        self._unacked.clear()
        self._seen_requests.clear()
        self.view.Dispose()


class Stage2Form(PrototypeForm):
    def __init__(self, runtime=None):
        super().__init__()
        self.runtime = runtime
        # Replace only the phase-1 placeholder body. The frozen titlebar and
        # WindowHostAdapter remain the same instances and use the same logic.
        placeholder_font = self.body.Font
        self.Controls.Remove(self.body)
        self.body.Dispose()

        self.webview = None
        creation_error = None
        try:
            self.webview = WebView2()
            self.webview.Dock = getattr(DockStyle, "None")
            self.webview.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
            props = CoreWebView2CreationProperties()
            isolated_webview_data = os.environ.get("WEAVIEN_P3_3_WEBVIEW2_USER_DATA")
            props.UserDataFolder = str(Path(isolated_webview_data).resolve() if isolated_webview_data
                                       else Path(tempfile.gettempdir()) / "Weavien-Stage2-WebView2")
            browser_args = os.environ.get("WEAVIEN_P3_3_WEBVIEW2_BROWSER_ARGS", "").strip()
            if browser_args:
                props.AdditionalBrowserArguments = browser_args
            self.webview.CreationProperties = props
            self.Controls.Add(self.webview)
            self.webview.SendToBack()
        except Exception as exc:
            creation_error = str(exc)
            if self.webview is not None:
                try:
                    self.webview.Dispose()
                except Exception:
                    pass
                self.webview = None

        self.error_panel = Panel()
        self.error_panel.Dock = getattr(DockStyle, "None")
        self.error_panel.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
        self.error_panel.BackColor = Color.FromArgb(246, 248, 251)
        self.error_panel.Visible = bool(creation_error)
        self.error_label = Label()
        self.error_label.Dock = DockStyle.Fill
        self.error_label.TextAlign = __import__("System.Drawing", fromlist=["ContentAlignment"]).ContentAlignment.MiddleCenter
        self.error_label.ForeColor = Color.FromArgb(130, 48, 48)
        self.error_label.Font = placeholder_font
        self.error_panel.Controls.Add(self.error_label)
        self.Controls.Add(self.error_panel)
        self.error_panel.SendToBack()
        self.titlebar.BringToFront()

        page_path = (Path(runtime.config.page_path).resolve()
                     if runtime is not None and getattr(runtime.config, "page_path", None)
                     else Path(__file__).resolve().with_name("stage2_test.html"))
        self.bridge = None
        self.python_host = None
        if self.webview is not None:
            self.bridge = Stage2WebViewBridge(self, self.webview, page_path)
            if self.runtime is None:
                self.python_host = P22HostCoordinator(self, self.bridge)
            else:
                self.python_host = self.runtime.attach_gui_host(self, self.bridge)
            self.adapter.onWindowStateChanged(
                lambda state: self.bridge.send("window.state", {"state": str(state)})
            )
        else:
            self.error_label.Text = f"WebView2 控件创建失败。\n{creation_error}"
        self.Resize += self._layout_webview
        self.Shown += self._layout_webview
        self.FormClosed += self._dispose_stage2
        self._was_minimized = False
        self.Resize += self._track_window_restore
        if self.bridge is not None:
            for menu in self.titlebar._menus.values():
                menu.Closed += self._on_native_menu_closed
        self._layout_webview(self, None)

    def _layout_webview(self, sender, args):
        top = int(self.titlebar.Height)
        width = max(1, int(self.ClientSize.Width))
        height = max(1, int(self.ClientSize.Height) - top)
        bounds = (Point(0, top), Size(width, height))
        if self.webview is not None:
            self.webview.Location, self.webview.Size = bounds
        self.error_panel.Location, self.error_panel.Size = bounds

    def _on_native_menu_closed(self, sender, args):
        if (self.bridge is not None and not self.bridge.closed
                and not any(menu.Visible for menu in self.titlebar._menus.values())):
            self.bridge.send("host.focus", {"reason": "native-menu-closed"})

    def _track_window_restore(self, sender, args):
        state = str(self.adapter.getWindowState())
        if state == "Minimized":
            self._was_minimized = True
        elif self._was_minimized and state != "Minimized":
            self._was_minimized = False
            if self.bridge is not None and not self.bridge.closed:
                self.bridge.send("host.focus", {"reason": "window-restored"})

    def _on_command(self, command):
        if command in {"minimize", "maximize", "close"}:
            super()._on_command(command)
        elif command == "ai":
            if self.bridge:
                self.bridge.send("ai.toggle", {"source": "native-titlebar"})
        else:
            if self.bridge:
                self.bridge.send("menu.command", {"command": str(command)})
            if self.python_host:
                self.python_host.send("menu.command", {"command": str(command)})

    def _dispose_stage2(self, sender, args):
        if self.python_host:
            self.python_host.dispose()
        if self.bridge:
            self.bridge.dispose()
        elif self.webview is not None:
            self.webview.Dispose()


def _run_sta(runtime=None):
    from System.Threading import ApartmentState, Thread, ThreadStart

    thread_errors = []

    def run_form():
        try:
            Application.EnableVisualStyles()
            Application.SetCompatibleTextRenderingDefault(False)
            form = Stage2Form(runtime=runtime)
            Application.Run(form)
        except Exception as exc:
            thread_errors.append(exc)

    gui_thread = Thread(ThreadStart(run_form))
    gui_thread.SetApartmentState(ApartmentState.STA)
    gui_thread.Start()
    while gui_thread.IsAlive:
        # Yield the Python GIL while the STA callback enters Python/.NET events.
        time.sleep(0.1)
    if thread_errors:
        raise RuntimeError("WinForms GUI host failed") from thread_errors[0]


if __name__ == "__main__":
    # Keep this former P2.2 command as a compatibility redirect. P3 startup
    # composition and lifecycle now live only in the experiment root app.py.
    from app import main
    raise SystemExit(main())
