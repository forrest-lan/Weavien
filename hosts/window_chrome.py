"""Windows main-window chrome with the standard Win32 resize frame."""

import json
import sys


CLOSE_MESSAGE = ["pywebviewEventHandler", '{"nodeId":"weavien-native-close","event":{"type":"close"}}', "weavien-native-close"]


class WindowsWindowChrome:
    def __init__(self, window):
        self.window = window
        self.enabled = False

    def action(self, action):
        if sys.platform != "win32":
            return {"ok": False, "unavailable": True}
        if action not in {"enable", "state", "drag", "resize-top", "minimize", "toggle-maximize"}:
            return {"ok": False, "error": "未知窗口操作"}
        try:
            return self._on_ui_thread(action)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Window chrome action failed: %s", action)
            return {"ok": False, "error": "窗口操作失败"}

    def _extend_client_top(self, hwnd, user32):
        from ctypes import POINTER, WINFUNCTYPE, WinDLL, c_size_t, c_ssize_t, cast, wintypes

        callback_type = WINFUNCTYPE(c_ssize_t, wintypes.HWND, wintypes.UINT,
                                    wintypes.WPARAM, wintypes.LPARAM, c_size_t, c_size_t)
        controls = WinDLL("comctl32")
        controls.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        controls.DefSubclassProc.restype = c_ssize_t
        controls.SetWindowSubclass.argtypes = [wintypes.HWND, callback_type, c_size_t, c_size_t]
        controls.RemoveWindowSubclass.argtypes = [wintypes.HWND, callback_type, c_size_t]

        @callback_type
        def chrome_proc(handle, message, wparam, lparam, subclass_id, data):
            if message == 0x0083 and lparam and not user32.IsZoomed(handle):  # WM_NCCALCSIZE
                # Both message forms begin with the proposed client rectangle.
                rect = cast(lparam, POINTER(wintypes.RECT)).contents
                top = rect.top
                result = controls.DefSubclassProc(handle, message, wparam, lparam)
                rect.top = top
                return result
            if message == 0x0082:  # WM_NCDESTROY
                controls.RemoveWindowSubclass(handle, chrome_proc, subclass_id)
            return controls.DefSubclassProc(handle, message, wparam, lparam)

        if not controls.SetWindowSubclass(hwnd, chrome_proc, 1, 0):
            return False
        self._chrome_proc = chrome_proc
        self._remove_chrome_proc = lambda: controls.RemoveWindowSubclass(hwnd, chrome_proc, 1)
        return True

    def _install_close_message(self, form):
        from System import Action

        # pywebview's event envelope has no result callback. The reserved node
        # id has no DOM binding, so only this window's listener handles it.
        control = form.browser.webview

        def receive(sender, args):
            try:
                message = json.loads(args.WebMessageAsJson)
            except (TypeError, ValueError):
                return
            if message == CLOSE_MESSAGE and not form.IsDisposed:
                form.BeginInvoke(Action(lambda: None if form.IsDisposed else form.Close()))

        control.WebMessageReceived += receive
        self._close_message_handler = receive

    def _on_ui_thread(self, action):
        from System import Action
        from ctypes import WinDLL, wintypes
        from ctypes import byref

        form = self.window.native
        user32 = WinDLL("user32", use_last_error=True)
        user32.GetWindowLongW.argtypes = [wintypes.HWND, wintypes.INT]
        user32.SetWindowLongW.argtypes = [wintypes.HWND, wintypes.INT, wintypes.LONG]
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *([wintypes.INT] * 4), wintypes.UINT]
        user32.IsZoomed.argtypes = [wintypes.HWND]
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.GetCursorPos.argtypes = [wintypes.LPPOINT]
        result = {"ok": False}

        def run():
            hwnd = form.Handle.ToInt64()
            if action == "enable" and not self.enabled:
                style = user32.GetWindowLongW(hwnd, -16)  # GWL_STYLE
                if not style:
                    return
                # Remove the caption and keep WS_THICKFRAME, so Windows still
                # owns edge/corner resizing and window work-area constraints.
                if not self._extend_client_top(hwnd, user32):
                    return
                user32.SetWindowLongW(hwnd, -16, style & ~0x00C00000)
                applied = user32.GetWindowLongW(hwnd, -16)
                if applied & 0x00C00000 or not user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37):
                    self._remove_chrome_proc()
                    user32.SetWindowLongW(hwnd, -16, style)
                    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37)
                    return
                try:
                    self._install_close_message(form)
                except Exception:
                    self._remove_chrome_proc()
                    user32.SetWindowLongW(hwnd, -16, style)
                    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0x37)
                    raise
                self.enabled = True
            if not self.enabled:
                return

            maximized = bool(user32.IsZoomed(hwnd))
            if action in {"drag", "resize-top"}:
                if action == "resize-top" and maximized:
                    return
                if not user32.GetAsyncKeyState(1) & 0x8000:
                    return
                position = wintypes.POINT()
                if not user32.GetCursorPos(byref(position)):
                    return
                user32.ReleaseCapture()
                coordinates = (position.x & 0xFFFF) | ((position.y & 0xFFFF) << 16)
                hit = 12 if action == "resize-top" else 2  # HTTOP or HTCAPTION
                user32.PostMessageW(hwnd, 0x00A1, hit, coordinates)
            elif action == "minimize":
                user32.PostMessageW(hwnd, 0x0112, 0xF020, 0)
            elif action == "toggle-maximize":
                user32.PostMessageW(hwnd, 0x0112, 0xF120 if maximized else 0xF030, 0)
            result.update(ok=True, maximized=maximized)

        form.Invoke(Action(run))
        return result
