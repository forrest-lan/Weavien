"""P3 application runtime composition for the accepted P2.2 host prototype."""
from __future__ import annotations

import queue
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from p2_2_gui_host_api import PythonServiceProcess
from .bootstrap import RuntimeBootstrap
from .registry import ServiceRegistry
from .adapters.mock_host import MockGUIHost


@dataclass(frozen=True)
class RuntimeConfig:
    gui_host_id: str = "winforms"
    page_path: Path | None = None


class GUIHostFactoryRegistry:
    """Explicit host selection point; factories receive Runtime, not controls."""
    def __init__(self):
        self._factories = {}

    def register(self, host_id, factory):
        host_id = str(host_id).strip()
        if not host_id or host_id in self._factories or not callable(factory):
            raise ValueError(f"invalid or duplicate GUI Host factory: {host_id!r}")
        self._factories[host_id] = factory

    def create(self, host_id, runtime):
        try:
            factory = self._factories[str(host_id)]
        except KeyError as exc:
            raise ValueError(f"unknown GUI Host: {host_id}") from exc
        host = factory(runtime)
        if host is None or not callable(getattr(host, "run", None)) or not callable(getattr(host, "close", None)):
            raise TypeError(f"GUI Host factory {host_id!r} returned an invalid Host")
        return host

    @property
    def choices(self):
        return tuple(self._factories)


class _MessageRelay:
    """Buffer early service messages until the STA GUI coordinator exists."""
    def __init__(self):
        self._lock = threading.Lock()
        self._target = None
        self._pending = []

    def __call__(self, message):
        with self._lock:
            target = self._target
            if target is None:
                self._pending.append(message)
                return
        target(message)

    def attach(self, target):
        with self._lock:
            self._target = target
            pending, self._pending = self._pending, []
        for message in pending:
            target(message)


class PythonServiceOwner:
    """Runtime-owned lifecycle for the P2.2 protocol-compatible service."""
    def __init__(self, service_path: Path, on_exit=None):
        self.service_path = service_path
        self.relay = _MessageRelay()
        self.process = None
        self.on_exit = on_exit or (lambda code: None)
        self._ready = threading.Event()
        self._exited = threading.Event()
        self._exit_code = None
        self._ever_started = False

    def start(self):
        if self._ever_started:
            raise RuntimeError("Python service owner is single-use")
        self._ever_started = True
        self.process = PythonServiceProcess(
            sys.executable, self.service_path, self._handle_message,
            on_exit=self._on_exit, timeout_seconds=8,
        )
        if not self._ready.wait(timeout=5):
            code = self._exit_code if self._exited.is_set() else "ready-timeout"
            try:
                self.process.dispose()
            finally:
                self.process = None
            raise RuntimeError(f"Python service failed to become ready: {code}")
        if self._exited.is_set() or self.process.process.poll() is not None:
            code = self._exit_code if self._exit_code is not None else self.process.process.poll()
            process, self.process = self.process, None
            process.dispose()
            raise RuntimeError(f"Python service exited during startup: {code}")

    def _handle_message(self, message):
        if isinstance(message, dict) and message.get("type") == "host.ready":
            self._ready.set()
        self.relay(message)

    def _on_exit(self, code):
        self._exit_code = code
        self._exited.set()
        self._ready.set()
        self.on_exit(code)

    def close(self):
        process, self.process = self.process, None
        if process is not None:
            process.dispose()


class P22WinFormsHost:
    """Uses the accepted P2.2 WinForms/WebView2 implementation behind a host boundary."""
    capabilities = frozenset()

    def __init__(self, runtime):
        self.runtime = runtime
        self._coordinator = None
        self._form = None
        self._startup_failed = False

    def attach(self, form, bridge):
        from native_titlebar_stage2 import P22HostCoordinator
        if self._startup_failed or self.runtime.bootstrap.state.value == "FAILED":
            raise RuntimeError("Runtime service failed before WinForms Host became ready")
        if self.runtime.python_service.process is None:
            raise RuntimeError("Python service must start before GUI Host attachment")
        self._form = form
        self._coordinator = P22HostCoordinator(
            form, bridge, service_process=self.runtime.python_service.process, owns_service=False
        )
        self.runtime.python_service.relay.attach(self._coordinator._from_python)
        return self._coordinator

    def run(self):
        if sys.platform != "win32":
            raise OSError("The P2.2 WinForms GUI Host prototype is Windows-only")
        if self._startup_failed:
            raise RuntimeError("GUI Host cannot start after a Runtime service failure")
        from native_titlebar_stage2 import _run_sta
        _run_sta(runtime=self.runtime)

    def close(self):
        # FormClosed disposes the WebView bridge. RuntimeBootstrap owns the child process.
        form = self._form
        if form is not None and not form.IsDisposed:
            try:
                if form.InvokeRequired:
                    from System import Action
                    form.BeginInvoke(Action(form.Close))
                else:
                    form.Close()
            except Exception:
                pass
        self._coordinator = None
        self._form = None

    def request_close(self):
        """Ask the UI thread to leave its message loop; safe from service threads."""
        form = self._form
        if form is None or form.IsDisposed:
            self._startup_failed = True
            return
        try:
            if form.InvokeRequired:
                from System import Action
                form.BeginInvoke(Action(form.Close))
            else:
                form.Close()
        except Exception:
            # The Runtime owns final disposal and will close the form in unwind.
            pass

    @property
    def capabilities(self):
        return frozenset() if self._coordinator is None else self._coordinator.host_services.capabilities

    def get_capabilities(self):
        return () if self._coordinator is None else self._coordinator.host_services.get_capabilities()

    def get_service(self, service_name):
        if self._coordinator is None:
            raise RuntimeError("GUI Host services are not ready until WebView2 initialization completes")
        return self._coordinator.contract_services.get(service_name)

    def require_capability(self, capability_id):
        if self._coordinator is None:
            raise NotImplementedError(f"host capability unavailable before initialization: {capability_id}")
        return self._coordinator.host_services.require_capability(capability_id)


class WeavienP3Runtime:
    """Composition root. Business services and GUI implementation are injected."""
    def __init__(self, root: Path, on_error=None, *, config=None,
                 gui_host_factory=None, service_factory=None,
                 document_service_provider=None, editor_adapter_provider=None):
        self.root = Path(root).resolve()
        self.config = config or RuntimeConfig()
        self.registry = ServiceRegistry()
        self.host_factories = GUIHostFactoryRegistry()
        self.host_factories.register("winforms", lambda runtime: P22WinFormsHost(runtime))
        self.host_factories.register("mock", lambda runtime: MockGUIHost())
        if gui_host_factory is not None:
            # Custom injection is explicit and receives only the Runtime boundary.
            self.host_factories.register("custom", gui_host_factory)
        self.gui_host = self.host_factories.create(self.config.gui_host_id, self)
        self.python_service = (service_factory(self.root, self._service_exited)
                               if service_factory else
                               PythonServiceOwner(self.root / "p2_2_python_service.py", self._service_exited))
        self.registry.register("gui_host", self.gui_host)
        self.registry.register("python_service", self.python_service)
        if document_service_provider is not None:
            self.registry.register("document_service", document_service_provider(self.registry))
        if editor_adapter_provider is not None:
            self.registry.register("editor_adapter", editor_adapter_provider(self.registry))
        self.registry.freeze()
        self.bootstrap = RuntimeBootstrap(
            services=[self.python_service], host=self.gui_host, on_error=on_error
        )

    def _service_exited(self, code):
        self.bootstrap.service_failed("python-service", code)

    def attach_gui_host(self, form, bridge):
        if self.bootstrap.state.value not in {"READY", "RUNNING"}:
            raise RuntimeError(f"Runtime cannot attach GUI Host while {self.bootstrap.state.value}")
        attach = getattr(self.gui_host, "attach", None)
        if not callable(attach):
            raise RuntimeError("selected GUI Host does not expose the WinForms attachment hook")
        return attach(form, bridge)

    def run(self):
        self.bootstrap.run()


def run_transport_self_test(root: Path, timeout: float = 4.0) -> list[str]:
    """Headless smoke test for app startup, P2.2 protocol compatibility and shutdown."""
    received = queue.Queue()
    process = PythonServiceProcess(
        sys.executable, root.resolve() / "p2_2_python_service.py", received.put
    )
    seen = []
    try:
        ready = received.get(timeout=timeout)
        if ready["type"] != "host.ready":
            raise RuntimeError("Python service did not announce host.ready")
        seen.append("python.host.ready")
        process.send("host.ready", {"capabilities": ["window.command", "menu.update", "host.ping"]})
        required = {"window.command", "menu.update", "host.ping"}
        while required:
            message = received.get(timeout=timeout)
            kind = message["type"]
            if kind in required:
                required.remove(kind)
                seen.append(kind)
            if kind == "host.ping":
                process.send("host.pong", {"ref_request_id": message["request_id"]})
        seen.append("host.shutdown")
        return seen
    finally:
        process.dispose()

