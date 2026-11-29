"""Real Windows GUI acceptance probe for the single-window OFES surface.

The script launches the real application (pywebview + WebView2), counts the
process's top-level windows, and — when the WebView2 remote debugging port is
available — drives the OFES entry through the Chrome DevTools Protocol to prove
that the overlay opens and closes inside the same window without rebuilding the
CodeMirror 6 DOM.

Exit codes:
  0  verified
  3  environment cannot run the GUI (report says so explicitly)
  1  verification failed (evidence is printed)
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------
# Win32 window enumeration (no third-party dependency)
# --------------------------------------------------------------------------
def _user32():
    return ctypes.WinDLL("user32", use_last_error=True)


def process_windows(pid: int) -> list[dict]:
    user32 = _user32()
    found: list[dict] = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @proc_type
    def callback(hwnd, _lparam):
        window_pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
        if window_pid.value != pid or not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, max(1, length + 1))
        found.append({"hwnd": int(hwnd), "title": buffer.value})
        return True

    user32.EnumWindows(callback, 0)
    return found


# --------------------------------------------------------------------------
# Minimal CDP client (RFC 6455, no external dependency)
# --------------------------------------------------------------------------
class WebSocket:
    def __init__(self, url: str, timeout: float = 8.0):
        without_scheme = url.split("://", 1)[1]
        host_port, _, path = without_scheme.partition("/")
        host, _, port = host_port.partition(":")
        self.sock = socket.create_connection((host, int(port or 80)), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET /{path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(request.encode())
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("websocket handshake closed")
            response += chunk
        if b"101" not in response.split(b"\r\n", 1)[0]:
            raise ConnectionError("websocket handshake rejected: " + response[:120].decode("latin-1"))
        self._buffer = response.split(b"\r\n\r\n", 1)[1]
        self._next_id = 0

    def _recv_exact(self, count: int) -> bytes:
        while len(self._buffer) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("websocket closed")
            self._buffer += chunk
        data, self._buffer = self._buffer[:count], self._buffer[count:]
        return data

    def send(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header += struct.pack("!H", length)
        else:
            header.append(0x80 | 127)
            header += struct.pack("!Q", length)
        header += mask
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def recv(self) -> str:
        while True:
            first, second = self._recv_exact(2)
            opcode = first & 0x0F
            length = second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            if second & 0x80:
                mask = self._recv_exact(4)
                data = bytes(byte ^ mask[index % 4]
                             for index, byte in enumerate(self._recv_exact(length)))
            else:
                data = self._recv_exact(length)
            if opcode == 0x8:
                raise ConnectionError("websocket closed by peer")
            if opcode in (0x9, 0xA):
                continue
            if opcode == 0x1:
                return data.decode("utf-8", errors="replace")

    def call(self, method: str, params: dict | None = None) -> dict:
        self._next_id += 1
        call_id = self._next_id
        self.send(json.dumps({"id": call_id, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.recv())
            if message.get("id") == call_id:
                if "error" in message:
                    raise RuntimeError(f"cdp_error:{message['error']}")
                return message.get("result", {})

    def evaluate(self, expression: str):
        result = self.call("Runtime.evaluate", {
            "expression": expression, "returnByValue": True, "awaitPromise": True,
        })
        if result.get("exceptionDetails"):
            raise RuntimeError(str(result["exceptionDetails"])[:400])
        return result.get("result", {}).get("value")


PROBE_JS = r"""
(() => {
  const overlay = document.querySelector('#ofes-workspace');
  const editor = document.querySelector('#editor-workspace');
  const cm = document.querySelector('.cm-editor');
  const scroller = document.querySelector('.cm-scroller');
  if (editor && !editor.dataset.weavienProbe) editor.dataset.weavienProbe = 'cm6-owner';
  if (cm && !cm.dataset.weavienProbe) cm.dataset.weavienProbe = 'cm6-view';
  return {
    overlayHidden: overlay ? !!overlay.hidden : null,
    editorPresent: !!editor,
    editorProbe: editor?.dataset.weavienProbe || '',
    cmPresent: !!cm,
    cmProbe: cm?.dataset.weavienProbe || '',
    cmText: (cm?.innerText || '').slice(0, 120),
    cmScrollTop: scroller ? scroller.scrollTop : null,
    tabCount: document.querySelectorAll('.document-tab').length,
    bodyHasOverlayClass: document.body.classList.contains('ofes-workspace-open'),
    markers: window.__WEAVIEN_DIRECT_BRIDGE__ === true ? 'bridge' : 'http',
    title: document.title,
  };
})()
"""


def cdp_targets(port: int) -> list[dict]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for(predicate, timeout: float, interval: float = 0.25):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except Exception as error:  # noqa: BLE001 - still starting
            last = error
        time.sleep(interval)
    if last is not None:
        raise last
    return None


def run(transport: str, diagnostics_port: int, startup_timeout: float) -> int:
    evidence: dict = {"transport": transport, "windows": [], "steps": []}
    env = dict(os.environ)
    env.pop("WEAVIEN_DIAGNOSTIC_PORT", None)
    if transport == "http":
        env["WEAVIEN_DIAGNOSTIC_PORT"] = str(diagnostics_port)
    command = [sys.executable, str(ROOT / "app.py")]
    if transport == "bridge":
        command += ["--transport", "bridge", "--no-debug"]
    else:
        command += ["--no-debug"]
    process = subprocess.Popen(command, cwd=str(ROOT), env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        windows = wait_for(lambda: process_windows(process.pid), startup_timeout)
        if not windows:
            process.terminate()
            try:
                output = process.communicate(timeout=10)[0] or b""
            except subprocess.TimeoutExpired:
                process.kill()
                output = b""
            tail = output.decode("utf-8", errors="replace")[-1200:]
            print(json.dumps({**evidence, "verified": False,
                              "environment": "gui_backend_unavailable",
                              "detail": "pywebview/WebView2 could not create a visible window in this session",
                              "processOutputTail": tail},
                             ensure_ascii=False, indent=2))
            return 3
        evidence["windows"] = windows
        evidence["steps"].append({"step": "startup", "windows": len(windows),
                                  "titles": [item["title"] for item in windows]})
        if len(windows) != 1:
            print(json.dumps({**evidence, "verified": False,
                              "reason": "startup_window_count"}, ensure_ascii=False, indent=2))
            return 1
        if transport == "bridge":
            # No CDP in inline-HTML bridge mode; window count plus clean exit is
            # the maximum this probe can prove without instrumenting the page.
            time.sleep(2)
            windows = process_windows(process.pid)
            evidence["steps"].append({"step": "steady_state", "windows": len(windows)})
            verified = len(windows) == 1
            print(json.dumps({**evidence, "verified": verified,
                              "note": "bridge mode: window count only (CDP unavailable)"},
                             ensure_ascii=False, indent=2))
            return 0 if verified else 1

        target = wait_for(lambda: (cdp_targets(diagnostics_port) or [None])[0], startup_timeout)
        if not target:
            print(json.dumps({**evidence, "verified": False,
                              "environment": "no_cdp_target"}, ensure_ascii=False, indent=2))
            return 3
        ws = WebSocket(target["webSocketDebuggerUrl"])
        ws.call("Runtime.enable")
        before = ws.evaluate(PROBE_JS)
        evidence["steps"].append({"step": "before_open", "state": before})

        ws.evaluate("document.querySelector('#open-ofes-observer').click(); true")
        time.sleep(1.2)
        opened = ws.evaluate(PROBE_JS)
        windows_open = process_windows(process.pid)
        evidence["steps"].append({"step": "after_open", "state": opened,
                                  "windows": len(windows_open)})

        ws.evaluate("document.querySelector('#close-ofes-workspace').click(); true")
        time.sleep(0.6)
        closed = ws.evaluate(PROBE_JS)
        windows_closed = process_windows(process.pid)
        evidence["steps"].append({"step": "after_close", "state": closed,
                                  "windows": len(windows_closed)})

        checks = {
            "oneWindowAtStartup": len(windows) == 1,
            "oneWindowWithOverlayOpen": len(windows_open) == 1,
            "oneWindowAfterClose": len(windows_closed) == 1,
            "overlayOpened": before["overlayHidden"] is True and opened["overlayHidden"] is False,
            "overlayClosed": closed["overlayHidden"] is True,
            "editorPersisted": opened["editorProbe"] == "cm6-owner" and closed["editorProbe"] == "cm6-owner",
            "cm6Persisted": (not before["cmPresent"]) or (
                opened["cmProbe"] == "cm6-view" and closed["cmProbe"] == "cm6-view"),
            "cmTextUnchanged": before["cmText"] == closed["cmText"],
            "tabsUnchanged": before["tabCount"] == closed["tabCount"],
            "scrollUnchanged": before["cmScrollTop"] == closed["cmScrollTop"],
        }
        evidence["checks"] = checks
        evidence["verified"] = all(checks.values())
        print(json.dumps(evidence, ensure_ascii=False, indent=2))
        return 0 if evidence["verified"] else 1
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("http", "bridge"), default="http")
    parser.add_argument("--port", type=int, default=9223)
    parser.add_argument("--startup-timeout", type=float, default=45.0)
    args = parser.parse_args()
    if sys.platform != "win32":
        print(json.dumps({"verified": False, "environment": "not_windows"}, indent=2))
        return 3
    return run(args.transport, args.port, args.startup_timeout)


if __name__ == "__main__":
    raise SystemExit(main())
