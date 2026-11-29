"""P3.3 composition for the existing Weavien Core behind a WinForms Host."""
from __future__ import annotations

from pathlib import Path

from hosts.native_shell_api import NativeShellAPI
from hosts.native_shell_compat import NativeShellCompatibilityAdapter
from hosts.p3_3_diagnostics import emit
from weavien.interfaces import RuntimeServer


class WeavienApplicationServices:
    """Owns existing Core services and the two separate HTTP API boundaries."""

    def __init__(self, app_module, *, data_root: Path, enable_ofes=False, interactive_ofes=False):
        self.app = app_module
        self.data_root = Path(data_root).resolve()
        self.enable_ofes = bool(enable_ofes)
        self.interactive_ofes = bool(interactive_ofes)
        self.host = None
        self.bridge = None
        self.document_api = None
        self.compat_api = None
        self.server = None
        self.recovery = None
        self._started = False
        self._closed = False
        self.template_editor_window = None
        self.daily_template_window = None
        self.bootstrap_script = (Path(__file__).with_name("native_shell_compat_bootstrap.js")
                                 .read_text(encoding="utf-8"))

    def start(self):
        if self._started:
            raise RuntimeError("Weavien ApplicationServices can only start once")
        self._started = True
        emit("application_services", "start", "started", result="initializing")
        try:
            value = self._start_services()
            emit("application_services", "start", "completed", result="ready")
            return value
        except Exception as error:
            emit("application_services", "start", "failed", result="exception",
                 exception=error, include_stack=True)
            try:
                self.close()
            finally:
                raise

    def _start_services(self):
        from runtime import HostRuntime, RuntimeBridge
        from hosts.application_paths import application_paths
        from weavien.core.recovery import WorkspaceRecovery

        self.host = HostRuntime(self.data_root)
        self.bridge = RuntimeBridge(self.host)
        self.app._RUNTIME = self.host
        self.app._RUNTIME_BRIDGE = self.bridge
        self.app.ROOT, _ignored_data = application_paths(Path(self.app.__file__).resolve().parent)
        self.app.USER_DATA = self.data_root

        self._store, _extensions, self.document_api, resources = self.app.build_application(
            enable_ofes=self.enable_ofes, interactive_ofes=self.interactive_ofes
        )
        self.bridge.start_file_sync()
        self.recovery = WorkspaceRecovery(self._store, self.data_root / "workspace-recovery.json")
        self.recovery.start()

        self.native_api = NativeShellAPI(self.bridge)
        self.compat_api = NativeShellCompatibilityAdapter(self.native_api)
        self.server = RuntimeServer(
            self.app.ROOT, self.document_api.invoke, resources=resources,
            host_api=self.compat_api,
        )
        self.server.start()
        return self

    def bind_host(self, form, coordinator, dialogs, window_chrome, dispatcher=None):
        if self._closed or not self._started or self.server is None:
            raise RuntimeError("application services are not ready")
        self.host.files.set_dialog(dialogs)
        self.host.office.set_launcher(self.app.DesktopAppLauncher())
        self.host.office.set_printer(self.app.BrowserPdfPrinter())
        self.native_api._window_chrome = window_chrome
        self.form, self.coordinator = form, coordinator
        # Reuse the existing template services and their constrained API
        # objects; only their window factory changes for the WinForms Host.
        from hosts.template_editor_window import TemplateEditorWindow
        from hosts.daily_template_window import DailyTemplateWindow
        from hosts.winforms_auxiliary_windows import WinFormsAuxiliaryWindowFactory
        from hosts.direct_bridge import DirectAssetReader

        if dispatcher is None:
            raise RuntimeError("WinForms dispatcher is required for auxiliary windows")
        factory = WinFormsAuxiliaryWindowFactory(form, dispatcher)
        self.template_editor_window = TemplateEditorWindow(
            self.bridge, self.app_url, create_window=factory,
            editor_url=self.server.template_editor_url,
            asset_reader=DirectAssetReader(self.app.ROOT),
        )
        self.daily_template_window = DailyTemplateWindow(self.bridge, create_window=factory)
        self.bridge.set_template_editor_window(self.template_editor_window)
        self.bridge.set_daily_template_window(self.daily_template_window)

        def guard_template_editor_close(sender, args):
            if not self.template_editor_window.allow_main_close():
                args.Cancel = True
        form.FormClosing += guard_template_editor_close
        form.FormClosed += lambda sender, args: self._close_auxiliary_windows()

    def _close_auxiliary_windows(self):
        for window in (self.template_editor_window, self.daily_template_window):
            if window is not None:
                try:
                    window.shutdown()
                except Exception as error:
                    emit("aux_window", "shutdown", "failed", result="cleanup_error",
                         exception=error, include_stack=True)
        if self.bridge is not None:
            self.bridge.set_template_editor_window(None)
            self.bridge.set_daily_template_window(None)

    @property
    def app_url(self):
        if self.server is None:
            raise RuntimeError("HTTP RuntimeServer is not started")
        return self.server.app_url

    def close(self):
        if self._closed:
            return
        self._closed = True
        emit("application_services", "close", "started", result="stopping")
        errors = []
        self._close_auxiliary_windows()
        if self.server is not None:
            try:
                self.server.stop()
            except Exception as error:
                errors.append(error)
            self.server = None
        if self.compat_api is not None:
            try:
                self.compat_api.close()
            except Exception as error:
                errors.append(error)
        if self.bridge is not None:
            try:
                self.bridge.stop_file_sync()
            except Exception as error:
                errors.append(error)
        if self.host is not None:
            try:
                self.host.ai.shutdown()
            except Exception as error:
                errors.append(error)
        if self.document_api is not None:
            try:
                self.document_api.close()
            except Exception as error:
                errors.append(error)
        if self.recovery is not None:
            try:
                self.recovery.close()
            except Exception as error:
                errors.append(error)
        if errors:
            emit("application_services", "close", "failed", result="cleanup_error",
                 exception=errors[0], include_stack=True)
            raise RuntimeError(f"application cleanup had {len(errors)} error(s)") from errors[0]
        emit("application_services", "close", "completed", result="stopped")


class P3_3Runtime:
    """Lifecycle wrapper: P3 Bootstrap owns services and the selected GUI Host."""

    def __init__(self, app_module, *, data_root: Path,
                 enable_ofes=False, interactive_ofes=False):
        formal_root = Path(app_module.__file__).resolve().parent
        from p3_arch.runtime import RuntimeConfig, WeavienP3Runtime
        from hosts.p3_3_winforms_host import P3_3WinFormsHost

        self.application = WeavienApplicationServices(
            app_module, data_root=data_root,
            enable_ofes=enable_ofes, interactive_ofes=interactive_ofes,
        )
        self.runtime = WeavienP3Runtime(
            formal_root,
            config=RuntimeConfig(gui_host_id="custom", page_path=formal_root / "index.html"),
            gui_host_factory=lambda runtime: P3_3WinFormsHost(runtime),
        )
        self.runtime.p3_3_application = self.application
        self.runtime.bootstrap.add_service(self.application)

    def run(self):
        emit("runtime", "run", "started", result="initializing")
        try:
            self.runtime.run()
        except BaseException as error:
            emit("runtime", "run", "failed", result="exception", exception=error, include_stack=True)
            raise
        finally:
            state = getattr(getattr(self.runtime, "bootstrap", None), "state", None)
            emit("runtime", "run", "finished", result=getattr(state, "value", str(state or "unknown")))

