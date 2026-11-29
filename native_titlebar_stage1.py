"""Standalone phase-1 WinForms title bar prototype. Does not start Weavien."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path


def _enable_per_monitor_v2_before_winforms():
    """Keep Windows from bitmap-scaling this WinForms window between DPIs."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    setter = user32.SetProcessDpiAwarenessContext
    setter.argtypes = [ctypes.c_void_p]
    setter.restype = wintypes.BOOL
    # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 is the pseudo-handle -4.
    return bool(setter(ctypes.c_void_p(-4)))


_PER_MONITOR_V2_SET = _enable_per_monitor_v2_before_winforms()

def _set_weavien_app_user_model_id():
    if sys.platform != "win32":
        return False
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    setter = shell32.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes = [ctypes.c_wchar_p]
    setter.restype = ctypes.c_long
    return setter("Weavien.Desktop") == 0


_APP_USER_MODEL_ID_SET = _set_weavien_app_user_model_id()

import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
from System.Drawing import Color, Font, FontStyle, Icon, Point, Size, SizeF
from System.Windows.Forms import (Application, Button, Form, FormBorderStyle, Label,
                                 Panel, FlatStyle, DockStyle, MouseButtons, FormWindowState,
                                 ContextMenuStrip, ToolStripMenuItem, AnchorStyles,
                                 AutoScaleMode)


class WindowHostAdapter:
    """Host-neutral API. GUI-specific work is delegated to a backend."""
    def __init__(self, backend):
        self.backend = backend
        self._state_handlers = []
        self._menu_handlers = []
        self._save_handlers = []
        backend.subscribe_state(self._window_state_changed)
        backend.subscribe_closed(self._dispose)

    def minimize(self): self.backend.minimize()
    def maximize(self): self.backend.maximize()
    def restore(self): self.backend.restore()
    def close(self): self.backend.close()
    def getWindowState(self): return self.backend.get_state()
    def setTitle(self, value): self.backend.set_title(str(value))
    def onWindowStateChanged(self, callback): self._state_handlers.append(callback)
    def setSaveStatus(self, value):
        for handler in tuple(self._save_handlers): handler(str(value))
    def onSaveStatusChanged(self, callback): self._save_handlers.append(callback)
    def dispatchMenuCommand(self, command):
        for handler in tuple(self._menu_handlers): handler(command)
    def onMenuCommand(self, callback):
        self._menu_handlers.append(callback)
    def _window_state_changed(self, state):
        for callback in tuple(self._state_handlers): callback(state)

    def _dispose(self):
        self.backend.dispose()
        self._state_handlers.clear()
        self._menu_handlers.clear()
        self._save_handlers.clear()


class WinFormsWindowBackend:
    """WinForms implementation kept behind WindowHostAdapter."""
    def __init__(self, form):
        self.form = form
        self._state_handlers = []
        self._last_state = self.get_state()
        self._closed_handlers = []
        form.Resize += self._on_resize
        form.FormClosed += self._on_closed

    def minimize(self): self.form.WindowState = FormWindowState.Minimized
    def maximize(self): self.form.WindowState = FormWindowState.Maximized
    def restore(self): self.form.WindowState = FormWindowState.Normal
    def close(self): self.form.Close()
    def get_state(self): return str(self.form.WindowState)
    def set_title(self, value): self.form.Text = value
    def subscribe_state(self, callback): self._state_handlers.append(callback)
    def subscribe_closed(self, callback): self._closed_handlers.append(callback)
    def _on_resize(self, sender, args):
        state = self.get_state()
        if state == self._last_state: return
        self._last_state = state
        for callback in tuple(self._state_handlers): callback(state)
    def _on_closed(self, sender, args):
        for callback in tuple(self._closed_handlers): callback()
    def dispose(self):
        self.form.Resize -= self._on_resize
        self.form.FormClosed -= self._on_closed
        self._state_handlers.clear()
        self._closed_handlers.clear()


class NativeTitleBar(Panel):
    HEIGHT_DIP = 36
    RIGHT_WIDTH_DIP = 180
    THEMES = {
        "light": {
            "bar": Color.FromArgb(232, 238, 247),
            "text": Color.FromArgb(48, 58, 72),
            "muted": Color.FromArgb(105, 116, 132),
            "hover": Color.FromArgb(220, 228, 239),
            "pressed": Color.FromArgb(207, 218, 233),
            "line": Color.FromArgb(211, 219, 230),
            "menu": Color.FromArgb(249, 251, 254),
            "menu_hover": Color.FromArgb(228, 235, 245),
        },
        "dark": {
            "bar": Color.FromArgb(35, 39, 46),
            "text": Color.FromArgb(225, 229, 235),
            "muted": Color.FromArgb(158, 168, 181),
            "hover": Color.FromArgb(52, 59, 69),
            "pressed": Color.FromArgb(65, 73, 85),
            "line": Color.FromArgb(58, 65, 76),
            "menu": Color.FromArgb(43, 48, 57),
            "menu_hover": Color.FromArgb(60, 68, 80),
        },
    }

    def __init__(self, form, adapter):
        super().__init__()
        self.form, self.adapter = form, adapter
        self.Dock = DockStyle.Top
        self.Height = self.HEIGHT_DIP
        self.Padding = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(8, 0, 0, 0)
        self._palette = self.THEMES["light"]
        self._theme_name = "light"
        self._buttons = []
        self._button_geometry = []
        self._dpi = 96
        self._apply_palette()
        self._menus = {}
        self._menu_buttons = {}
        self._make_controls()
        self.MouseDown += self._drag
        adapter.onWindowStateChanged(self._state_changed)
        adapter.onSaveStatusChanged(self.set_status)
        self._dispose_handler = lambda sender, args: self._dispose_menus()
        self.form.FormClosed += self._dispose_handler

    def _button(self, text, width, parent, command=None, x=0):
        button = Button()
        button.Text, button.Width, button.Height = text, width, self.Height
        button.Location = Point(x, 0)
        button.FlatStyle = FlatStyle.Flat
        button.UseVisualStyleBackColor = False
        button.FlatAppearance.BorderSize = 0
        button.FlatAppearance.BorderColor = self._palette["bar"]
        button.FlatAppearance.MouseOverBackColor = self._palette["hover"]
        button.FlatAppearance.MouseDownBackColor = self._palette["pressed"]
        button.BackColor, button.ForeColor = self._palette["bar"], self._palette["text"]
        font_family = "Segoe UI" if text == "W  Weavien" else "Microsoft YaHei UI"
        button.Font = Font(font_family, 9.5,
                           FontStyle.Bold if text == "W  Weavien" else FontStyle.Regular)
        # WinForms Button uses GDI TextRenderer by default; keep that path
        # explicit so text is rasterized at the current monitor DPI.
        button.UseCompatibleTextRendering = False
        button.Margin = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(0)
        self._buttons.append(button)
        self._button_geometry.append((button, int(width), int(x), parent))
        if command in {"file", "edit", "format", "official", "help"}:
            self._menus[command] = ContextMenuStrip()
            self._menu_buttons[command] = button
            self._menus[command].BackColor = self._palette["menu"]
            self._menus[command].ForeColor = self._palette["text"]
            for item_text in ("测试命令一", "测试命令二"):
                item = ToolStripMenuItem(item_text)
                item.BackColor = self._palette["menu"]
                item.ForeColor = self._palette["text"]
                item.Click += lambda sender, args, key=command, text=item_text: self.adapter.dispatchMenuCommand(f"{key}:{text}")
                self._menus[command].Items.Add(item)
            button.Click += lambda sender, args, key=command, owner=button: self._toggle_menu(key, owner)
            button.MouseEnter += lambda sender, args, key=command, owner=button: self._switch_menu_on_hover(key, owner)
        elif command:
            button.Click += lambda sender, args: self.adapter.dispatchMenuCommand(command)
        parent.Controls.Add(button)
        return button

    def _toggle_menu(self, key, button):
        for other_key, menu in self._menus.items():
            if menu.Visible:
                if other_key == key:
                    menu.Close()
                    return
                menu.Close()
        menu = self._menus[key]
        menu.Show(button, Point(0, button.Height))

    def _switch_menu_on_hover(self, key, button):
        if any(menu.Visible for menu in self._menus.values()):
            self._toggle_menu(key, button)

    def _make_controls(self):
        left = Panel()
        left.Location, left.Size = Point(0, 0), Size(470, self.Height)
        left.BackColor = self._palette["bar"]
        self.left_panel = left
        self.Controls.Add(left)
        brand = self._button("Weavien", 104, left, x=8)
        brand_source = __import__("System.Drawing", fromlist=["Image"]).Image.FromFile(
            str(Path(__file__).resolve().parent / "assets" / "brand" / "weavien-mark.png"))
        brand.Image = __import__("System.Drawing", fromlist=["Bitmap"]).Bitmap(brand_source, Size(24, 24))
        brand_source.Dispose()
        brand.ImageAlign = __import__("System.Drawing", fromlist=["ContentAlignment"]).ContentAlignment.MiddleLeft
        brand.TextImageRelation = __import__("System.Windows.Forms", fromlist=["TextImageRelation"]).TextImageRelation.ImageBeforeText
        brand.Padding = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(7, 0, 0, 0)
        x = 112
        for title, key in (("文件", "file"), ("编辑", "edit"), ("格式", "format"),
                           ("公文", "official"), ("帮助", "help")):
            self._button(title, 54, left, key, x=x)
            x += 54
        right = Panel()
        right.Size, right.BackColor = Size(self.RIGHT_WIDTH_DIP, self.Height), self._palette["bar"]
        self.right_panel = right
        self.Controls.Add(right)
        self._button("✦", 36, right, "ai", x=0).AccessibleName = "AI 助手"
        self._buttons[-1].Font = Font("Segoe UI Symbol", 12, FontStyle.Regular)
        self._button("−", 40, right, "minimize", x=40)
        self._button("□", 40, right, "maximize", x=84)
        self._button("×", 40, right, "close", x=128)
        self.status = Label()
        self.status.Text, self.status.AutoSize = "已保存", False
        self.status.Width, self.status.Height = 90, self.Height
        self.status.TextAlign = __import__("System.Drawing", fromlist=["ContentAlignment"]).ContentAlignment.MiddleCenter
        self.status.Font = Font("Microsoft YaHei UI", 9.5, FontStyle.Regular)
        self.status.UseCompatibleTextRendering = False
        self.status.ForeColor = self._palette["muted"]
        self.status.BackColor = self._palette["bar"]
        self.Controls.Add(self.status)
        self.divider = Panel()
        self.divider.Height = 1
        self.divider.BackColor = self._palette["line"]
        self.divider.Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
        self.divider.Location = Point(0, self.Height - 1)
        self.divider.Width = self.Width
        self.Controls.Add(self.divider)
        self.divider.BringToFront()
        self.Resize += self._place_status
        self._place_status(self, None)

    def _place_status(self, sender, args):
        self.left_panel.Location = Point(0, 0)
        right_width = round(self.RIGHT_WIDTH_DIP * self._dpi / 96)
        self.right_panel.Location = Point(max(0, self.ClientSize.Width - right_width), 0)
        self.status.Location = Point(max(0, (self.ClientSize.Width - self.status.Width) // 2), 0)
        self.divider.Width = self.ClientSize.Width
        self.divider.Location = Point(0, self.ClientSize.Height - 1)

    def apply_dpi(self, dpi):
        """Scale fixed titlebar geometry from its 96-DPI design units once."""
        dpi = max(96, int(dpi))
        self._dpi = dpi
        scale = dpi / 96.0
        scaled = lambda value: max(1, round(value * scale))
        self.Height = scaled(self.HEIGHT_DIP)
        self.left_panel.Size = Size(scaled(470), self.Height)
        self.left_panel.Padding = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(scaled(8), 0, 0, 0)
        for button, width, x, parent in self._button_geometry:
            button.Size = Size(scaled(width), self.Height)
            button.Location = Point(scaled(x), 0)
        self.right_panel.Size = Size(scaled(self.RIGHT_WIDTH_DIP), self.Height)
        self.status.Size = Size(scaled(90), self.Height)
        self.divider.Height = scaled(1)
        self._place_status(self, None)

    def _apply_palette(self):
        self.BackColor = self._palette["bar"]
        self.ForeColor = self._palette["text"]
        for child in getattr(self, "_buttons", []):
            child.BackColor = self._palette["bar"]
            child.ForeColor = self._palette["text"]
            child.FlatAppearance.MouseOverBackColor = self._palette["hover"]
            child.FlatAppearance.MouseDownBackColor = self._palette["pressed"]
        if hasattr(self, "status"):
            self.status.BackColor = self._palette["bar"]
            self.status.ForeColor = self._palette["muted"]
        if hasattr(self, "divider"):
            self.divider.BackColor = self._palette["line"]
        for menu in getattr(self, "_menus", {}).values():
            menu.BackColor, menu.ForeColor = self._palette["menu"], self._palette["text"]
            for item in menu.Items:
                item.BackColor, item.ForeColor = self._palette["menu"], self._palette["text"]

    def set_theme(self, theme_name):
        if theme_name not in self.THEMES:
            raise ValueError(f"unsupported theme: {theme_name}")
        self._theme_name = theme_name
        self._palette = self.THEMES[theme_name]
        self._apply_palette()

    def set_status(self, text):
        value = str(text or "")
        if value == "已连接": value = ""
        self.status.Text = value
        self.status.Visible = bool(value)

    def _dispose_menus(self):
        for menu in getattr(self, "_menus", {}).values():
            menu.Dispose()
        self.form.FormClosed -= self._dispose_handler

    def _state_changed(self, state):
        restore = state == "Maximized"
        for button in self._buttons:
            if button.Text in {"□", "⧉"}: button.Text = "⧉" if restore else "□"
        self._apply_palette()

    def _drag(self, sender, event):
        if event.Button == MouseButtons.Left:
            hwnd = self.form.Handle.ToInt64()
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.ReleaseCapture()
            user32.SendMessageW(wintypes.HWND(hwnd), 0x00A1, 2, 0)


class PrototypeForm(Form):
    WS_THICKFRAME = 0x00040000
    def __init__(self):
        super().__init__()
        self.Text = "Weavien NativeTitleBar — Phase 1"
        # All titlebar geometry is scaled explicitly from 96-DPI design units;
        # disabling WinForms' second automatic pass prevents double scaling.
        icon_path = Path(__file__).resolve().parent / "assets" / "brand" / "weavien-app.ico"
        if icon_path.is_file(): self.Icon = Icon(str(icon_path))
        self.AutoScaleMode = getattr(AutoScaleMode, "None")
        self.ClientSize = Size(1180, 760)
        self.MinimumSize = Size(680, 420)
        self.FormBorderStyle = getattr(FormBorderStyle, "None")
        self.BackColor = Color.FromArgb(246, 248, 251)
        self.backend = WinFormsWindowBackend(self)
        self.adapter = WindowHostAdapter(self.backend)
        self.titlebar = NativeTitleBar(self, self.adapter)
        self.Controls.Add(self.titlebar)
        self.titlebar.BringToFront()
        body = Label()
        body.Dock = DockStyle.Fill
        body.Text = "阶段一：WinForms 原生顶部栏测试窗口\n\n菜单点击只触发适配器命令，不包含 Weavien 业务逻辑。"
        body.TextAlign = __import__("System.Drawing", fromlist=["ContentAlignment"]).ContentAlignment.MiddleCenter
        body.Font = Font("Microsoft YaHei UI", 18, FontStyle.Regular)
        body.ForeColor = Color.FromArgb(80, 91, 106)
        self.body = body
        self.Controls.Add(body)
        body.SendToBack()
        self.adapter.onMenuCommand(self._on_command)
        self.Shown += self._enable_resize_frame
        self.Shown += self._apply_initial_monitor_dpi
        self.DpiChanged += self._on_dpi_changed

    def _current_window_dpi(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetDpiForWindow.argtypes = [wintypes.HWND]
        user32.GetDpiForWindow.restype = wintypes.UINT
        return max(96, int(user32.GetDpiForWindow(wintypes.HWND(self.Handle.ToInt64()))))

    def _apply_initial_monitor_dpi(self, sender, args):
        self._set_dpi_geometry(self._current_window_dpi(), initial=True)

    def _on_dpi_changed(self, sender, args):
        self._set_dpi_geometry(self._current_window_dpi(), initial=False)

    def _set_dpi_geometry(self, dpi, initial=False):
        self._layout_dpi = dpi
        scale = dpi / 96.0
        self.titlebar.apply_dpi(dpi)
        self.MinimumSize = Size(round(680 * scale), round(420 * scale))
        if initial:
            self.ClientSize = Size(round(1180 * scale), round(760 * scale))
        self.titlebar._place_status(self.titlebar, None)

    def _enable_resize_frame(self, sender, args):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = wintypes.HWND(self.Handle.ToInt64())
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.UINT]
        style = user32.GetWindowLongW(hwnd, -16)
        user32.SetWindowLongW(hwnd, -16, style | self.WS_THICKFRAME)
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37)

    def _on_command(self, command):
        if command == "minimize": self.adapter.minimize()
        elif command == "maximize":
            if self.WindowState == FormWindowState.Maximized: self.adapter.restore()
            else: self.adapter.maximize()
        elif command == "close": self.adapter.close()
        elif command == "ai": self.titlebar.set_status("AI 助手入口（阶段一占位）")
        elif ":" in command: self.titlebar.set_status(f"已触发：{command}")
        else: self.titlebar.set_status(f"菜单点击：{command}")


if __name__ == "__main__":
    if sys.platform != "win32": raise SystemExit("Windows only")
    Application.EnableVisualStyles()
    Application.SetCompatibleTextRenderingDefault(False)
    Application.Run(PrototypeForm())
