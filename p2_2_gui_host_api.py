"""P2.2 host-neutral capability contracts and bounded JSONL process transport.

The service layer deliberately exposes Python data contracts only. WinForms and
WebView2 objects stay inside the stage-2 host process.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import json
import threading
import uuid
try:
    from hosts.p3_3_diagnostics import emit
except Exception:  # P2.2 standalone use remains independent of the P3.3 copy.
    def emit(*_args, **_kwargs):
        return None


PROTOCOL_VERSION = "1.0"
MAX_LINE_BYTES = 256 * 1024


class HostErrorCode(str, Enum):
    UNSUPPORTED = "unsupported"
    INVALID_MESSAGE = "invalid_message"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    CANCELLED = "cancelled"
    INTERNAL = "internal"


@dataclass(frozen=True)
class HostMessage:
    version: str
    type: str
    request_id: str
    payload: dict

    def as_dict(self) -> dict:
        return {"version": self.version, "type": self.type,
                "request_id": self.request_id, "payload": self.payload}

    @classmethod
    def create(cls, message_type: str, payload: dict | None = None, request_id: str | None = None):
        return cls(PROTOCOL_VERSION, message_type, request_id or f"p22-{uuid.uuid4().hex}", payload or {})

    @classmethod
    def parse(cls, value):
        if not isinstance(value, dict) or value.get("version") != PROTOCOL_VERSION:
            raise ValueError("unsupported protocol version")
        if not isinstance(value.get("type"), str) or not value["type"]:
            raise ValueError("missing message type")
        if not isinstance(value.get("request_id"), str) or not value["request_id"]:
            raise ValueError("missing request_id")
        if not isinstance(value.get("payload"), dict):
            raise ValueError("payload must be an object")
        return cls(value["version"], value["type"], value["request_id"], value["payload"])


CAPABILITIES = {
    "WindowService": ["minimize", "maximize", "restore", "close", "getState", "setTitle", "setSize", "getSize", "focus"],
    "MenuService": ["registerMenu", "executeCommand", "updateMenuState"],
    "DialogService": ["openFile", "saveFile", "selectDirectory", "showMessage"],
    "ClipboardService": ["readText", "writeText"],
    "WebRuntimeService": ["sendMessage", "subscribe", "getRuntimeState", "reload", "executeScript"],
    "LifecycleService": ["onReady", "onClosing", "onClosed", "dispose"],
}


class PythonServiceProcess:
    """JSONL subprocess channel. Output is dispatched on a daemon reader thread."""
    def __init__(self, executable, script, on_message, on_exit=None, timeout_seconds=15):
        import subprocess
        import sys

        self.timeout_seconds = timeout_seconds
        self.on_message = on_message
        self.on_exit = on_exit or (lambda code: None)
        self._write_lock = threading.Lock()
        self._closed = threading.Event()
        self._disposed = False
        self._pending = {}
        self._pending_lock = threading.Lock()
        self.process = subprocess.Popen(
            [executable or sys.executable, str(script)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
        )
        emit("python_service", "spawn", "created", result="running",
             child_pid=self.process.pid, process_kind="python-jsonl")
        self._stdout_thread = threading.Thread(target=self._read_stdout, name="p22-python-host-out", daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr, name="p22-python-host-err", daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    def send(self, message_type, payload=None, request_id=None):
        if self._closed.is_set() or self.process.poll() is not None:
            raise RuntimeError("Python service is unavailable")
        message = HostMessage.create(message_type, payload, request_id)
        line = json.dumps(message.as_dict(), ensure_ascii=False, separators=(",", ":"))
        if len(line.encode("utf-8")) > MAX_LINE_BYTES:
            raise ValueError("message exceeds protocol limit")
        with self._write_lock:
            self.process.stdin.write(line + "\n")
            self.process.stdin.flush()
        return message.request_id

    def _read_stdout(self):
        try:
            for line in self.process.stdout:
                if self._closed.is_set():
                    break
                if len(line.encode("utf-8", errors="replace")) > MAX_LINE_BYTES:
                    self.on_message({"version": PROTOCOL_VERSION, "type": "host.error",
                                     "request_id": f"invalid-{uuid.uuid4().hex}",
                                     "payload": {"code": HostErrorCode.INVALID_MESSAGE.value,
                                                 "message": "oversize message"}})
                    continue
                try:
                    message = HostMessage.parse(json.loads(line)).as_dict()
                except Exception:
                    self.on_message({"version": PROTOCOL_VERSION, "type": "host.error",
                                     "request_id": f"invalid-{uuid.uuid4().hex}",
                                     "payload": {"code": HostErrorCode.INVALID_MESSAGE.value,
                                                 "message": "invalid JSONL message"}})
                    continue
                self.on_message(message)
        finally:
            self._closed.set()
            self._fail_pending()
            code = self.process.poll()
            emit("python_service", "process_exit", "observed",
                 result=("normal_exit" if code == 0 else
                         "requested_shutdown_nonzero" if self._disposed else "abnormal_exit"),
                 child_pid=self.process.pid, exit_code=code,
                 termination_kind="dispose" if self._disposed else
                 "unsolicited_normal" if code == 0 else "external")
            try:
                self.on_exit(code)
            except Exception:
                # Exit observers must not terminate the reader thread before
                # the process pipes and pending requests have been settled.
                pass

    def _read_stderr(self):
        # Do not persist child stderr. Keep the pipe drained to avoid backpressure.
        try:
            for _ in self.process.stderr:
                if self._closed.is_set():
                    break
        except Exception:
            pass

    def _fail_pending(self):
        with self._pending_lock:
            pending = tuple(self._pending.values())
            self._pending.clear()
        for event, result in pending:
            result["error"] = HostErrorCode.UNAVAILABLE.value
            event.set()

    def dispose(self):
        import subprocess
        if self._disposed:
            return
        self._disposed = True
        emit("python_service", "dispose", "requested", result="shutdown_requested",
             child_pid=self.process.pid, termination_kind="host.shutdown")
        if not self._closed.is_set():
            try:
                self.send("host.shutdown", {})
            except Exception:
                pass
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            emit("python_service", "terminate", "requested", result="timeout",
                 child_pid=self.process.pid, termination_kind="terminate")
            try:
                self.process.terminate()
            except OSError:
                pass
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                emit("python_service", "kill", "requested", result="terminate_timeout",
                     child_pid=self.process.pid, termination_kind="kill")
                try:
                    self.process.kill()
                except OSError:
                    pass
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired as exc:
                    emit("python_service", "dispose", "failed", result="exit_timeout",
                         child_pid=self.process.pid, exception=exc, include_stack=True)
                    raise TimeoutError("Python service did not exit after terminate and kill") from exc
        emit("python_service", "dispose", "completed", result="stopped",
             child_pid=self.process.pid, exit_code=self.process.poll(),
             termination_kind="dispose")
        self._closed.set()
        self._fail_pending()
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except Exception:
                pass
        for thread in (self._stdout_thread, self._stderr_thread):
            if thread.is_alive() and thread is not threading.current_thread():
                thread.join(timeout=0.5)


class WindowService:
    def __init__(self, adapter): self._adapter = adapter
    def minimize(self): self._adapter.minimize()
    def maximize(self): self._adapter.maximize()
    def restore(self): self._adapter.restore()
    def close(self): self._adapter.close()
    def getState(self): return self._adapter.getWindowState()
    def setTitle(self, title): self._adapter.setTitle(title)
    def setSize(self, width, height):
        self._adapter.backend.form.Size = __import__("System.Drawing", fromlist=["Size"]).Size(int(width), int(height))
    def getSize(self):
        form = self._adapter.backend.form
        return {"width": int(form.Width), "height": int(form.Height)}
    def focus(self): self._adapter.backend.form.Activate()


class MenuService:
    def __init__(self, titlebar): self._titlebar = titlebar
    def registerMenu(self, key, *_args, **_kwargs):
        if key not in self._titlebar._menus:
            raise ValueError("menu registration is restricted to the existing NativeTitleBar menus")
        return {"key": key, "item_count": int(self._titlebar._menus[key].Items.Count)}
    def executeCommand(self, command): self._titlebar.adapter.dispatchMenuCommand(command)
    def updateMenuState(self, key, text, enabled=True):
        menu = self._titlebar._menus[key]
        if menu.Items.Count:
            menu.Items[0].Text = str(text)
            menu.Items[0].Enabled = bool(enabled)


class DialogService:
    def __init__(self, forms, owner=None): self._forms, self._owner = forms, owner
    def _show(self, dialog):
        return dialog.ShowDialog(self._owner) if self._owner is not None else dialog.ShowDialog()
    def openFile(self, filters=None):
        dialog = self._forms.OpenFileDialog()
        if filters:
            dialog.Filter = str(filters)
        try:
            return str(dialog.FileName) if self._show(dialog) == self._forms.DialogResult.OK else None
        finally:
            dialog.Dispose()
    def saveFile(self, default_name="", filters=None):
        dialog = self._forms.SaveFileDialog()
        dialog.FileName = str(default_name)
        if filters: dialog.Filter = str(filters)
        try:
            return str(dialog.FileName) if self._show(dialog) == self._forms.DialogResult.OK else None
        finally:
            dialog.Dispose()
    def selectDirectory(self, initial_directory=None):
        dialog = self._forms.FolderBrowserDialog()
        try:
            if initial_directory:
                dialog.SelectedPath = str(initial_directory)
            return str(dialog.SelectedPath) if self._show(dialog) == self._forms.DialogResult.OK else None
        finally:
            dialog.Dispose()
    def showMessage(self, text):
        self._forms.MessageBox.Show(str(text), "P2.2 GUI Host", self._forms.MessageBoxButtons.OK)


class ClipboardService:
    def __init__(self, forms): self._forms = forms
    def readText(self): return str(self._forms.Clipboard.GetText())
    def writeText(self, value): self._forms.Clipboard.SetText(str(value))


class WebRuntimeService:
    """Narrow wrapper around the existing Stage2WebViewBridge."""
    def __init__(self, bridge): self._bridge, self._subscribers = bridge, {}
    def sendMessage(self, message_type, payload=None): return self._bridge.send(message_type, payload)
    def subscribe(self, event_type, callback):
        listeners = self._subscribers.setdefault(str(event_type), [])
        listeners.append(callback)
        def unsubscribe():
            if callback in listeners: listeners.remove(callback)
        return unsubscribe
    def publish(self, event_type, message):
        for callback in tuple(self._subscribers.get(str(event_type), ())): callback(message)
    def getRuntimeState(self): return "ready" if self._bridge.frontend_ready else "starting"
    def reload(self): self._bridge.view.CoreWebView2.Reload()
    def executeScript(self, script): return self._bridge.view.CoreWebView2.ExecuteScriptAsync(str(script))


class LifecycleService:
    def __init__(self): self._ready, self._closing, self._closed, self._disposed = [], [], [], False
    def onReady(self, callback): self._ready.append(callback)
    def onClosing(self, callback): self._closing.append(callback)
    def onClosed(self, callback): self._closed.append(callback)
    def notify_ready(self):
        for callback in tuple(self._ready): callback()
    def notify_closing(self):
        for callback in tuple(self._closing): callback()
    def dispose(self):
        if self._disposed: return
        self._disposed = True
        for callback in tuple(self._closed): callback()
        self._ready.clear(); self._closing.clear(); self._closed.clear()
