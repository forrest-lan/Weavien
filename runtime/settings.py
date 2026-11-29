from __future__ import annotations

import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable


DEFAULT_SETTINGS: dict[str, Any] = {
    "appearance": {
        "theme": "light",
        "readingTheme": "classic",
        "customCss": "",
        "customCssName": "",
        "readingCustomCss": "",
        "readingCustomCssName": "",
        "accent": "#4f6f9f",
        "uiFontPreset": "system",
        "uiFontWeight": "medium",
        "uiTextContrast": "high",
        "toolbar": True,
        "statusbar": True,
        # Right-docked AI panel visibility. Shell state, never document Source.
        "aiPanel": False,
        # Dock widths owned by the shell drag handles. Chrome geometry only.
        "sidebarWidth": 276,
        "aiPanelWidth": 380,
    },
    "editor": {"lineNumbers": False, "fontPreset": "clean", "fontSize": 16, "chineseMarkdownInput": False},
    # Presentation-only visual layout, never document Source or CM6 behavior.
    "renderLayout": {
        "preset": "compact",
        "imageMaxWidth": 640,
        "imageMaxHeight": 300,
        "mermaidMaxHeight": 480,
        "mindmapMaxHeight": 300,
        "mathPadding": 0.06,
    },
    "files": {"recent": [], "currentDirectory": "", "workspaceDirectory": ""},
    # Daily Workbench launch state: user-owned plan text and per-task hide
    # decisions. Never document Source; the panel only reads documents.
    "dailyWorkbench": {"version": 2, "showOnLaunch": True, "days": {}, "taskState": {}},
    "documentStyle": "markdown",
    "officialDoc": {"enabled": False},
}


class SettingsStore:
    """Python-owned persistent application settings.

    Settings are application state, never document Source.  No GUI framework is
    referenced here, so a future host can reuse the same store unchanged.
    """

    def __init__(self, path: Path | str | None = None, defaults: dict[str, Any] | None = None) -> None:
        self.path = Path(path) if path else None
        self.defaults = deepcopy(defaults or DEFAULT_SETTINGS)
        self._data = deepcopy(self.defaults)
        self._listeners: list[Callable[[str, Any], None]] = []
        if self.path and self.path.exists():
            self._load()

    @staticmethod
    def _merge(base: dict[str, Any], extra: dict[str, Any] | None) -> dict[str, Any]:
        out = deepcopy(base)
        for key, value in (extra or {}).items():
            if isinstance(value, dict) and isinstance(out.get(key), dict):
                out[key] = SettingsStore._merge(out[key], value)
            else:
                out[key] = deepcopy(value)
        return out

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = self._merge(self.defaults, raw)
        except Exception as exc:  # noqa: BLE001
            print(f"[Settings] load failed: {exc}")

    def _save(self) -> None:
        """Atomically persist a complete settings snapshot (never truncate the last good file)."""
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=self.path.name + ".", suffix=".tmp", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(self._data, stream, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _commit(self, values: dict[str, Any], path: str, notification: Any) -> None:
        """Persist once, then notify. Failed writes retain the previous settings."""
        previous = self._data
        self._data = values
        try:
            self._save()
        except Exception:
            self._data = previous
            raise
        self._notify(path, notification)

    def snapshot(self) -> dict[str, Any]:
        return deepcopy(self._data)

    def get(self, path: str = "") -> Any:
        if not path:
            return self.snapshot()
        cur: Any = self._data
        for key in [part for part in str(path).split(".") if part]:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(key)
        return deepcopy(cur)

    def set(self, path: str, value: Any) -> Any:
        keys = [part for part in str(path).split(".") if part]
        if not keys:
            raise ValueError("setting path is required")
        updated = deepcopy(self._data)
        cur = updated
        for key in keys[:-1]:
            child = cur.get(key)
            if not isinstance(child, dict):
                child = {}
                cur[key] = child
            cur = child
        cur[keys[-1]] = deepcopy(value)
        self._commit(updated, path, value)
        return value

    def update(self, values: dict[str, Any]) -> dict[str, Any]:
        updated = self._merge(self._data, values or {})
        self._commit(updated, "*", updated)
        return self.snapshot()

    def reset(self) -> dict[str, Any]:
        updated = deepcopy(self.defaults)
        self._commit(updated, "*", updated)
        return self.snapshot()

    def on_change(self, fn: Callable[[str, Any], None]) -> Callable[[], None]:
        self._listeners.append(fn)
        return lambda: self._listeners.remove(fn) if fn in self._listeners else None

    def _notify(self, path: str, value: Any) -> None:
        for fn in tuple(self._listeners):
            try:
                fn(path, deepcopy(value))
            except Exception as exc:  # noqa: BLE001
                print(f"[Settings] listener failed: {exc}")
