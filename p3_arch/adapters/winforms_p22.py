"""Capability adapter over the accepted P2.2 WinForms service objects.

The adapter accepts objects by dependency injection. No WinForms or WebView2
types are exposed to the runtime or business ports.
"""
from __future__ import annotations

from ..contracts import HostCapability


_CAPABILITY_METHODS = {
    "window.minimize": ("window", "minimize"),
    "window.maximize": ("window", "maximize"),
    "window.restore": ("window", "restore"),
    "window.close": ("window", "close"),
    "window.state": ("window", "getState"),
    "window.title": ("window", "setTitle"),
    "window.size": ("window", "setSize", "getSize"),
    "window.focus": ("window", "focus"),
    "menu.register": ("menu", "registerMenu"),
    "menu.command": ("menu", "executeCommand"),
    "menu.update": ("menu", "updateMenuState"),
    "dialog.open": ("dialogs", "openFile"),
    "dialog.save": ("dialogs", "saveFile"),
    "dialog.select_directory": ("dialogs", "selectDirectory"),
    "dialog.message": ("dialogs", "showMessage"),
    "clipboard.read_text": ("clipboard", "readText"),
    "clipboard.write_text": ("clipboard", "writeText"),
    "web.message": ("web_runtime", "sendMessage"),
    "web.subscribe": ("web_runtime", "subscribe"),
    "web.execute_script": ("web_runtime", "executeScript"),
    "web.runtime_state": ("web_runtime", "getRuntimeState"),
    "web.reload": ("web_runtime", "reload"),
    "lifecycle.ready": ("lifecycle", "onReady"),
    "lifecycle.closing": ("lifecycle", "onClosing"),
    "lifecycle.closed": ("lifecycle", "onClosed"),
    "lifecycle.dispose": ("lifecycle", "dispose"),
}


class P22WinFormsServices:
    def __init__(self, *, window, menu, dialogs, clipboard, web_runtime, lifecycle):
        self.window, self.menu, self.dialogs = window, menu, dialogs
        self.clipboard, self.web_runtime, self.lifecycle = clipboard, web_runtime, lifecycle

    @property
    def capabilities(self):
        return frozenset(item.capability_id for item in self.get_capabilities() if item.supported)

    def get_capabilities(self):
        result = []
        for capability_id, requirements in _CAPABILITY_METHODS.items():
            service_name, *methods = requirements
            service = getattr(self, service_name)
            supported = all(callable(getattr(service, method, None)) for method in methods)
            result.append(HostCapability(
                capability_id=capability_id,
                version="1.0",
                supported=supported,
                limitations=() if supported else (f"missing {service_name} method: {', '.join(methods)}",),
            ))
        return tuple(result)

    def require_capability(self, capability_id):
        result = next((item for item in self.get_capabilities() if item.capability_id == capability_id), None)
        if result is None or not result.supported:
            limitation = "unknown capability" if result is None else "; ".join(result.limitations)
            raise NotImplementedError(f"host capability unavailable: {capability_id} ({limitation})")
        return result

    def minimize(self): self.window.minimize()
    def maximize(self): self.window.maximize()
    def restore(self): self.window.restore()
    def close(self): self.window.close()
    def get_state(self): return str(self.window.getState())
    def set_title(self, value): self.window.setTitle(str(value))
    def set_size(self, width, height): self.window.setSize(int(width), int(height))
    def get_size(self): return self.window.getSize()
    def focus(self): self.window.focus()
    def register_menu(self, key, definition): return self.menu.registerMenu(key, definition)
    def execute_menu_command(self, value): self.menu.executeCommand(str(value))
    def update_menu(self, key, text, enabled=True): self.menu.updateMenuState(key, text, enabled)
    def open_file(self, filters=None): return self.dialogs.openFile(filters)
    def save_file(self, default_name="", filters=None): return self.dialogs.saveFile(default_name, filters)
    def select_directory(self, initial_directory=None): return self.dialogs.selectDirectory(initial_directory)
    def show_message(self, text): return self.dialogs.showMessage(str(text))
    def read_clipboard(self): return self.clipboard.readText()
    def write_clipboard(self, text): self.clipboard.writeText(str(text))
    def send_to_web(self, kind, payload=None): return self.web_runtime.sendMessage(kind, payload)
    def subscribe(self, kind, callback): return self.web_runtime.subscribe(kind, callback)
    def execute_script(self, script): return self.web_runtime.executeScript(script)
    def get_runtime_state(self): return str(self.web_runtime.getRuntimeState())
    def reload(self): return self.web_runtime.reload()
    def _subscribe_lifecycle(self, register, callback):
        active = [True]
        def guarded(*args):
            if active[0]:
                callback(*args)
        register(guarded)
        def unsubscribe(): active[0] = False
        return unsubscribe

    def on_ready(self, callback): return self._subscribe_lifecycle(self.lifecycle.onReady, callback)
    def on_closing(self, callback): return self._subscribe_lifecycle(self.lifecycle.onClosing, callback)
    def on_closed(self, callback): return self._subscribe_lifecycle(self.lifecycle.onClosed, callback)
    def dispose(self): self.lifecycle.dispose()


class _WindowContract:
    def __init__(self, service): self._service = service
    def minimize(self): return self._service.minimize()
    def maximize(self): return self._service.maximize()
    def restore(self): return self._service.restore()
    def close(self): return self._service.close()
    def get_state(self): return str(self._service.getState())
    def set_title(self, title): return self._service.setTitle(str(title))
    def set_size(self, width, height): return self._service.setSize(int(width), int(height))
    def get_size(self): return self._service.getSize()
    def focus(self): return self._service.focus()


class _MenuContract:
    def __init__(self, service): self._service = service
    def register_menu(self, key, definition): return self._service.registerMenu(key, definition)
    def execute_command(self, command): return self._service.executeCommand(str(command))
    def update_state(self, key, state):
        return self._service.updateMenuState(key, state.get("text", ""), state.get("enabled", True))


class _DialogContract:
    def __init__(self, service): self._service = service
    def open_file(self, filters=None): return self._service.openFile(filters)
    def save_file(self, default_name="", filters=None): return self._service.saveFile(default_name, filters)
    def select_directory(self): return self._service.selectDirectory()
    def show_message(self, text): return self._service.showMessage(str(text))


class _ClipboardContract:
    def __init__(self, service): self._service = service
    def read_text(self): return self._service.readText()
    def write_text(self, value): return self._service.writeText(str(value))


class _WebRuntimeContract:
    def __init__(self, service): self._service = service
    def send_message(self, kind, payload=None): return self._service.sendMessage(kind, payload)
    def subscribe(self, kind, callback): return self._service.subscribe(kind, callback)
    def execute_script(self, script): return self._service.executeScript(script)
    def get_runtime_state(self): return str(self._service.getRuntimeState())
    def reload(self): return self._service.reload()


class _LifecycleContract:
    def __init__(self, service): self._service = service
    def _subscribe(self, register, callback):
        active = [True]
        def guarded(*args):
            if active[0]: callback(*args)
        register(guarded)
        def unsubscribe(): active[0] = False
        return unsubscribe
    def on_ready(self, callback): return self._subscribe(self._service.onReady, callback)
    def on_closing(self, callback): return self._subscribe(self._service.onClosing, callback)
    def on_closed(self, callback): return self._subscribe(self._service.onClosed, callback)
    def dispose(self): return self._service.dispose()


class P22WinFormsServiceSet:
    """Named host-neutral capability services over P2.2's existing services."""
    _NAMES = {
        "WindowService": ("window", _WindowContract),
        "MenuService": ("menu", _MenuContract),
        "DialogService": ("dialogs", _DialogContract),
        "ClipboardService": ("clipboard", _ClipboardContract),
        "WebRuntimeService": ("web_runtime", _WebRuntimeContract),
        "LifecycleService": ("lifecycle", _LifecycleContract),
    }

    def __init__(self, *, window, menu, dialogs, clipboard, web_runtime, lifecycle):
        raw = locals().copy(); raw.pop("self")
        self._raw = raw
        self._adapters = {key: adapter(raw[attr]) for key, (attr, adapter) in self._NAMES.items()}

    def get(self, service_name):
        try:
            return self._adapters[str(service_name)]
        except KeyError as exc:
            raise LookupError(f"unknown GUI Host service: {service_name}") from exc

    @property
    def services(self):
        return tuple(self._adapters)

