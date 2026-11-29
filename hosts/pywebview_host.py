from __future__ import annotations

from typing import Any


class PyWebViewFileDialog:
    """pywebview-specific adapter for the runtime FileDialogPort."""

    def __init__(self, window: Any) -> None:
        self._window = window

    @staticmethod
    def _dialog_kind(name: str):
        import webview

        # Prefer the current pywebview API. Accessing legacy module constants
        # such as OPEN_DIALOG emits a deprecation warning in newer pywebview.
        file_dialog = getattr(webview, "FileDialog", None)
        if file_dialog is not None:
            current = getattr(file_dialog, name, None)
            if current is not None:
                return current

        # Compatibility fallback for older pywebview releases that predate
        # FileDialog. This path is never touched when the current API exists.
        legacy = getattr(webview, f"{name}_DIALOG", None)
        if legacy is not None:
            return legacy
        raise RuntimeError("pywebview file dialog API unavailable")

    def _choose(
        self,
        kind: str,
        *,
        default_name: str | None = None,
        file_types: tuple[str, ...] | None = None,
        initial_directory: str | None = None,
    ) -> str | None:
        kwargs: dict[str, Any] = {}
        if file_types is not None:
            kwargs["file_types"] = file_types
        if default_name is not None:
            kwargs["save_filename"] = default_name
        if kind == "OPEN":
            kwargs["allow_multiple"] = False
        if initial_directory:
            kwargs["directory"] = initial_directory
        try:
            picked = self._window.create_file_dialog(self._dialog_kind(kind), **kwargs)
        except TypeError:
            kwargs.pop("directory", None)
            picked = self._window.create_file_dialog(self._dialog_kind(kind), **kwargs)
        if not picked:
            return None
        return str(picked[0] if isinstance(picked, (list, tuple)) else picked)

    def choose_open_file(self, file_types: tuple[str, ...], initial_directory: str | None = None) -> str | None:
        return self._choose("OPEN", file_types=file_types, initial_directory=initial_directory)

    def choose_save_file(self, default_name: str, file_types: tuple[str, ...], initial_directory: str | None = None) -> str | None:
        return self._choose("SAVE", default_name=default_name, file_types=file_types, initial_directory=initial_directory)

    def choose_directory(self, initial_directory: str | None = None) -> str | None:
        return self._choose("FOLDER", initial_directory=initial_directory)


class DesktopAppLauncher:
    """OS launcher kept in the replaceable host adapter layer."""

    # Windows registers the executable that owns a document type under
    # "App Paths". Neither Word nor WPS is normally on PATH, so resolving only
    # through PATH reported the application as absent and then silently opened
    # the file in whatever else was registered for .docx.
    _APP_EXECUTABLES = {
        "word": ("WINWORD.EXE",),
        "wps": ("wps.exe",),
    }

    @staticmethod
    def _registry_app_path(executable: str) -> str | None:
        import os

        try:
            import winreg
        except ImportError:
            return None
        subkey = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{executable}"
        views = [0]
        for flag in ("KEY_WOW64_64KEY", "KEY_WOW64_32KEY"):
            value = getattr(winreg, flag, None)
            if value:
                views.append(value)
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in views:
                try:
                    with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view) as handle:
                        value, _ = winreg.QueryValueEx(handle, None)
                except OSError:
                    continue
                if value and os.path.exists(value):
                    return str(value)
        return None

    @classmethod
    def _find_windows_app(cls, app: str) -> str | None:
        import shutil

        for executable in cls._APP_EXECUTABLES.get(app, ()):
            found = shutil.which(executable) or shutil.which(executable.lower())
            if found:
                return found
        for executable in cls._APP_EXECUTABLES.get(app, ()):
            found = cls._registry_app_path(executable)
            if found:
                return found
        return None

    def open_path(self, path: str, app: str = "default") -> bool:
        import os
        import subprocess
        import sys

        if sys.platform.startswith("win"):
            if app in self._APP_EXECUTABLES:
                executable = self._find_windows_app(app)
                # Report the missing application instead of claiming success
                # while opening the document in an unrelated handler.
                if not executable:
                    return False
                subprocess.Popen([executable, path])
                return True
            os.startfile(path)  # type: ignore[attr-defined]
            return True
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, path])
        return True
