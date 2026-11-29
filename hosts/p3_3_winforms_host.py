"""P3.3 WinForms/WebView2 Host adapter over the accepted P2.2 window host."""
from __future__ import annotations

import re
import threading

from p3_arch.runtime import P22WinFormsHost
from hosts.sta_dispatcher import StaDispatcher
from hosts.p3_3_diagnostics import current_request_id, emit, new_id
from hosts.winforms_folder_picker import select_folder


class WinFormsDialogPort:
    def __init__(self, form, coordinator, dispatcher):
        self._form = form
        self._coordinator = coordinator
        self._dispatcher = dispatcher
        self._modal = threading.Lock()
        self._owner_lock = threading.Lock()
        self._active_request_id = None
        self._active_dialog_id = None
        self._closed = False

    @staticmethod
    def _filter(file_types):
        if isinstance(file_types, str) and "|" in file_types:
            return file_types
        pairs = []
        for item in tuple(file_types or ("All files (*.*)",)):
            value = str(item)
            match = re.search(r"\(([^()]*)\)\s*$", value)
            patterns = match.group(1).strip() if match else "*.*"
            patterns = patterns.replace(",", ";")
            pairs.extend((value, patterns))
        return "|".join(pairs) or "All files (*.*)|*.*"

    def _choose(self, callback, operation, request_id=None, dialog_id=None):
        request_id = request_id or current_request_id() or new_id("dialog")
        dialog_id = dialog_id or new_id("dialog-window")
        emit("file_dialog", operation, "request_received", request_id=request_id,
             dialog_id=dialog_id)
        if self._closed or self._form.IsDisposed:
            emit("file_dialog", operation, "rejected_closing", request_id=request_id,
                 dialog_id=dialog_id, result="host_closing")
            raise RuntimeError("host_closing")
        if not self._modal.acquire(blocking=False):
            with self._owner_lock:
                active_request_id = self._active_request_id
                active_dialog_id = self._active_dialog_id
            emit("file_dialog", operation, "rejected_busy", request_id=request_id,
                 dialog_id=dialog_id, active_request_id=active_request_id,
                 phase=active_dialog_id or "active", result="host_dialog_busy")
            raise RuntimeError("host_dialog_busy")
        with self._owner_lock:
            self._active_request_id = request_id
            self._active_dialog_id = dialog_id
        emit("file_dialog", operation, "lock_acquired", request_id=request_id,
             dialog_id=dialog_id, result="locked")
        try:
            return self._dispatcher.invoke(callback, timeout=180, operation=f"dialog.{operation}")
        except BaseException as error:
            emit("file_dialog", operation, "request_failed", request_id=request_id,
                 dialog_id=dialog_id, result="exception", exception=error, include_stack=True)
            raise
        finally:
            with self._owner_lock:
                self._active_request_id = None
                self._active_dialog_id = None
            self._modal.release()
            emit("file_dialog", operation, "lock_released", request_id=request_id,
                 dialog_id=dialog_id, result="released")

    def choose_open_file(self, file_types=(), initial_directory=None):
        forms = __import__("System.Windows.Forms", fromlist=["*"])
        request_id = current_request_id() or new_id("open")
        dialog_id = new_id("dialog-window")
        def show():
            dialog = forms.OpenFileDialog()
            emit("file_dialog", "open_file", "dialog_created", request_id=request_id,
                 dialog_id=dialog_id)
            dialog.Filter = self._filter(file_types)
            if initial_directory:
                dialog.InitialDirectory = str(initial_directory)
            try:
                emit("file_dialog", "open_file", "dialog_shown", request_id=request_id,
                     dialog_id=dialog_id, result="visible")
                result = dialog.ShowDialog(self._form)
                selected = result == forms.DialogResult.OK
                emit("file_dialog", "open_file", "dialog_closed", request_id=request_id,
                     dialog_id=dialog_id,
                     result="selected" if selected else "cancelled")
                return str(dialog.FileName) if selected else None
            except BaseException as error:
                emit("file_dialog", "open_file", "dialog_exception", request_id=request_id,
                     dialog_id=dialog_id, result="exception",
                     exception=error, include_stack=True)
                raise
            finally:
                dialog.Dispose()
                emit("file_dialog", "open_file", "dialog_disposed", request_id=request_id,
                     dialog_id=dialog_id, result="disposed")
        return self._choose(show, "open_file", request_id, dialog_id)

    def choose_save_file(self, default_name="", file_types=(), initial_directory=None):
        forms = __import__("System.Windows.Forms", fromlist=["*"])
        request_id = current_request_id() or new_id("save")
        dialog_id = new_id("dialog-window")
        def show():
            dialog = forms.SaveFileDialog()
            emit("file_dialog", "save_file", "dialog_created", request_id=request_id,
                 dialog_id=dialog_id)
            dialog.Filter = self._filter(file_types)
            dialog.FileName = str(default_name or "untitled")
            if initial_directory:
                dialog.InitialDirectory = str(initial_directory)
            try:
                emit("file_dialog", "save_file", "dialog_shown", request_id=request_id,
                     dialog_id=dialog_id, result="visible")
                result = dialog.ShowDialog(self._form)
                selected = result == forms.DialogResult.OK
                emit("file_dialog", "save_file", "dialog_closed", request_id=request_id,
                     dialog_id=dialog_id,
                     result="selected" if selected else "cancelled")
                return str(dialog.FileName) if selected else None
            except BaseException as error:
                emit("file_dialog", "save_file", "dialog_exception", request_id=request_id,
                     dialog_id=dialog_id, result="exception",
                     exception=error, include_stack=True)
                raise
            finally:
                dialog.Dispose()
                emit("file_dialog", "save_file", "dialog_disposed", request_id=request_id,
                     dialog_id=dialog_id, result="disposed")
        return self._choose(show, "save_file", request_id, dialog_id)

    def choose_directory(self, initial_directory=None):
        request_id = current_request_id() or new_id("directory")
        dialog_id = new_id("dialog-window")
        def show():
            try:
                emit("file_dialog", "select_directory", "show_requested", request_id=request_id,
                     dialog_id=dialog_id)
                selected = select_folder(self._form.Handle.ToInt64(), initial_directory)
                emit("file_dialog", "select_directory", "dialog_closed", request_id=request_id,
                     dialog_id=dialog_id,
                     result="selected" if selected is not None else "cancelled")
                return selected
            except BaseException as error:
                emit("file_dialog", "select_directory", "dialog_exception", request_id=request_id,
                     dialog_id=dialog_id, result="exception",
                     exception=error, include_stack=True)
                raise
        return self._choose(show, "select_directory", request_id, dialog_id)

    def read_clipboard_text(self):
        return self._dispatcher.invoke(lambda: str(__import__("System.Windows.Forms", fromlist=["Clipboard"]).Clipboard.GetText()), operation="clipboard.read_text")

    def write_clipboard_text(self, value):
        return self._dispatcher.invoke(lambda: __import__("System.Windows.Forms", fromlist=["Clipboard"]).Clipboard.SetText(str(value)), operation="clipboard.write_text")

    def close(self):
        self._closed = True


class WinFormsWindowChromePort:
    def __init__(self, coordinator, dispatcher):
        self._coordinator = coordinator
        self._dispatcher = dispatcher

    def action(self, action):
        name = str(action)
        if name == "enable":
            return {"ok": True, "maximized": str(self._coordinator.window.getState()) == "Maximized"}
        if name == "state":
            return {"ok": True, "maximized": str(self._coordinator.window.getState()) == "Maximized"}
        if name == "minimize":
            self._dispatcher.invoke(self._coordinator.window.minimize, operation="window.minimize")
            return {"ok": True}
        if name == "toggle-maximize":
            def toggle():
                if str(self._coordinator.window.getState()) == "Maximized":
                    self._coordinator.window.restore()
                else:
                    self._coordinator.window.maximize()
            self._dispatcher.invoke(toggle, operation="window.toggle_maximize")
            return {"ok": True}
        if name == "close":
            self._dispatcher.invoke(self._coordinator.window.close, operation="window.close")
            return {"ok": True}
        if name in {"drag", "resize-top"}:
            return {"ok": False, "unavailable": True, "error": "native titlebar owns window movement"}
        return {"ok": False, "error": "unsupported_window_action"}


class P3_3WinFormsHost(P22WinFormsHost):
    """Keeps P2.2's accepted Form/WebView2 lifecycle and supplies real app ports."""

    def __init__(self, runtime):
        super().__init__(runtime)
        self._dispatcher = None
        self._dialogs = None
        self._window_chrome = None

    def attach(self, form, bridge):
        emit("winforms_form", "attach", "started", result="created")
        coordinator = super().attach(form, bridge)
        self._dispatcher = StaDispatcher(
            lambda callback: form.BeginInvoke(__import__("System", fromlist=["Action"]).Action(callback)),
            lambda: not bool(form.InvokeRequired),
            timeout_seconds=180,
            max_pending=32,
        )
        self._dialogs = WinFormsDialogPort(form, coordinator, self._dispatcher)
        self._window_chrome = WinFormsWindowChromePort(coordinator, self._dispatcher)
        self.runtime.p3_3_application.bind_host(
            form, coordinator, self._dialogs, self._window_chrome, self._dispatcher
        )
        self._bind_native_chrome(form, bridge)
        emit("winforms_form", "attach", "completed", result="attached")
        return coordinator

    def run(self):
        application = self.runtime.p3_3_application
        self.runtime.native_shell_compat_script = application.bootstrap_script
        self.runtime.weavien_app_url = application.app_url
        super().run()

    def _bind_native_chrome(self, form, bridge):
        from System.Drawing import Font, FontStyle, Point, Size
        from System import Action
        from System.Windows.Forms import AnchorStyles, Timer

        bar = form.titlebar
        dpi = max(96, int(getattr(form, "DeviceDpi", 96)))
        scale = dpi / 96.0
        dim = lambda value: max(1, round(value * scale))

        # Preserve the formal outline toggle as the first left-side control.
        adjusted = []
        for button, width, x, parent in bar._button_geometry:
            if parent is bar.left_panel:
                button.Location = Point(dim(x + 36), 0)
                adjusted.append((button, width, x + 36, parent))
            else:
                adjusted.append((button, width, x, parent))
        bar._button_geometry[:] = adjusted
        bar.left_panel.Size = Size(dim(506), bar.Height)
        sidebar = bar._button("◧", 36, bar.left_panel, "sidebar", x=0)
        sidebar.AccessibleName = "切换文档大纲"
        sidebar.Font = Font("Segoe UI Symbol", 12, FontStyle.Regular)

        # Add the existing Daily Workbench action while retaining the accepted
        # AI and native window controls in one row.
        right_adjusted = []
        for button, width, x, parent in bar._button_geometry:
            if parent is bar.right_panel and button is not bar._buttons[-1]:
                # The newly added left button is the last global button; only
                # buttons parented by right_panel are shifted.
                button.Location = Point(dim(x + 36), 0)
                right_adjusted.append((button, width, x + 36, parent))
            else:
                right_adjusted.append((button, width, x, parent))
        bar._button_geometry[:] = right_adjusted
        bar.RIGHT_WIDTH_DIP = 204
        bar.right_panel.Size = Size(dim(204), bar.Height)
        daily = bar._button("▦", 36, bar.right_panel, "daily", x=0)
        daily.AccessibleName = "每日工作台"
        daily.Font = Font("Segoe UI Symbol", 12, FontStyle.Regular)
        bar._place_status(bar, None)

        # The HTML title row becomes a zero-flow invisible anchor for existing
        # menu popup positioning; actual visible chrome is the WinForms row.
        for key, button in bar._menu_buttons.items():
            menu = bar._menus[key]
            menu.Opening += lambda sender, args: setattr(args, "Cancel", True)
            # The frozen NativeTitleBar menu button only opens its native
            # ContextMenuStrip; P3 cancels that popup, so this is the single
            # route that forwards the menu heading into the WebView menu.
            button.Click += lambda sender, args, k=key: bridge.send(
                "menu.command", {"command": k}
            )

        # Native close is routed through the existing frontend close flow so
        # its unsaved-document confirmation and pending-save drain still run.
        form._weavien_close_approved = False
        form._weavien_close_pending = False
        close_timeout = Timer()
        close_timeout.Interval = 10000
        def reset_pending(sender, args):
            close_timeout.Stop()
            form._weavien_close_pending = False
        close_timeout.Tick += reset_pending
        form._weavien_close_timeout = close_timeout

        def accept_close():
            if form.IsDisposed:
                return
            form._weavien_close_pending = False
            form._weavien_close_approved = True
            close_timeout.Stop()
            if form.IsHandleCreated:
                form.BeginInvoke(Action(form.Close))

        def request_frontend_close(sender, args):
            emit("winforms_form", "close", "closing_requested",
                 result=("approved" if form._weavien_close_approved else
                         "cancelled_by_auxiliary_window" if args.Cancel else "frontend_confirmation"))
            # An existing template editor with unsaved content owns this close
            # attempt. Let its original confirmation flow decide first.
            if args.Cancel and not form._weavien_close_approved:
                return
            if form._weavien_close_approved:
                form._weavien_close_approved = False
                return
            args.Cancel = True
            if form._weavien_close_pending or bridge.closed:
                return
            form._weavien_close_pending = True
            close_timeout.Start()
            bridge.send("window.request-close", {"source": "native-window"})

        form.weavien_accept_close = accept_close
        form.FormClosing += request_frontend_close

        def form_closed(sender, args):
            emit("winforms_form", "close", "closed", result="disposed")
            self._dispose_ports()
        form.FormClosed += form_closed
        form.FormClosed += lambda sender, args: close_timeout.Dispose()

    def _dispose_ports(self):
        if self._dialogs is not None:
            self._dialogs.close()
        if self._dispatcher is not None:
            self._dispatcher.close()
        self._dispatcher = None
        self._dialogs = None
        self._window_chrome = None

    def close(self):
        form = getattr(self, "_form", None)
        if form is not None:
            form._weavien_close_approved = True
        self._dispose_ports()
        super().close()
