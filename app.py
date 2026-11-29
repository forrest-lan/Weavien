from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

from weavien.contracts import CommitMode, CommitPolicy, EditorBehavior
from weavien.core import (
    DocumentWorkspace,
    ContentRegistry,
    InteractionService,
    PresentationService,
    StaticBehaviorProvider,
)
from weavien.core.kernel import WeavienKernel
from weavien.core.format_router import FormatParserRouter
from weavien.extensions.markdown import build_markdown_plugin
from weavien.extensions.org import build_org_plugin
from weavien.product_plugins.surfaces import build_surface_plugins
from weavien.product_plugins.daily_workbench import build_daily_workbench_plugin
from weavien.product_plugins.image_assets import build_image_assets_plugin
from weavien.product_plugins.builtins import (
    build_workspace_status_plugin,
    make_agent_document_verifier,
    build_export_plugin,
)
from weavien.product_plugins.rag_knowledge import build_rag_knowledge_plugin
from weavien.product_plugins.document_import import build_document_import_plugin
from weavien.product_plugins.official_document import build_official_document_plugin
from weavien.product_plugins.markdown_standardization import build_markdown_standardization_plugin
from services.markdown_standardization import MarkdownStandardizationService
from services.knowledge import RagBridge
from services.importer import WordImportService
from hosts.native_shell_api import NativeShellAPI
from weavien.interfaces import DocumentProtocolAPI, LocalResourceGateway, RuntimeServer
from runtime import HostRuntime, RuntimeBridge
from hosts import BrowserPdfPrinter, DesktopAppLauncher, PyWebViewFileDialog
from hosts.native_history_menu import NativeHistoryMenu
from hosts.application_paths import application_paths, VERSION
from runtime.note_space import NoteSpaceProvider

ROOT, USER_DATA = application_paths(Path(__file__).resolve().parent)
BUILD_LABEL = VERSION

# Composition creates runtime capabilities; the pywebview transport facade
# lives in hosts/native_shell_api.py and receives only its bridge.
_RUNTIME = HostRuntime(USER_DATA)
_RUNTIME_BRIDGE = RuntimeBridge(_RUNTIME)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Weavien v{BUILD_LABEL} editor")
    parser.add_argument("--host", choices=("winforms", "legacy"), default="winforms",
                        help="select the new WinForms/WebView2 Host or the preserved pywebview startup")
    parser.add_argument("--transport", choices=("http", "bridge"), default="http", help="experimental bridge: no HTTP server")
    parser.add_argument("--browser", action="store_true", help="use system browser instead of pywebview")
    parser.add_argument("--no-open", action="store_true", help="do not open browser automatically")
    debug_options = parser.add_mutually_exclusive_group()
    debug_options.add_argument("--debug", dest="no_debug", action="store_false",
                               help="enable pywebview DevTools in the legacy source host")
    debug_options.add_argument("--no-debug", action="store_true",
                               help="disable pywebview DevTools (default)")
    parser.set_defaults(no_debug=True)
    parser.add_argument("--ofes-lab", action="store_true", help="open the Python-backed OFES durability test lab")
    parser.add_argument("--ofes-workbench", action="store_true", help="open the autonomous workbench for real workspace research and report drafting")
    return parser.parse_args()


def run_browser(url: str, *, no_open: bool = False) -> None:
    print(f"[Weavien] {url}")
    if not no_open:
        webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


def run_pywebview(url: str | None, *, debug: bool = False, template_editor_url: str | None = None, html: str | None = None,
                  direct_transport=None, template_editor_html: str | None = None) -> None:
    import webview

    if direct_transport is not None:
        from hosts.direct_bridge import DirectShellAPI
        api = DirectShellAPI(_RUNTIME_BRIDGE, direct_transport, ROOT)
    else:
        api = NativeShellAPI(_RUNTIME_BRIDGE)
    diagnostic_port = os.environ.get("WEAVIEN_DIAGNOSTIC_PORT") if direct_transport is None else None
    if diagnostic_port:
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(diagnostic_port)
    window = webview.create_window(
        f"Weavien v{BUILD_LABEL}",
        url=url,
        html=html,
        width=1180,
        height=800,
        min_size=(680, 400) if sys.platform == "win32" else (200, 100),
        js_api=api,
    )
    from hosts.window_chrome import WindowsWindowChrome
    api._window_chrome = WindowsWindowChrome(window)
    from hosts.template_editor_window import TemplateEditorWindow
    assets = None
    if direct_transport is not None:
        from hosts.direct_bridge import DirectAssetReader
        assets = DirectAssetReader(ROOT)
    template_editor = TemplateEditorWindow(_RUNTIME_BRIDGE, url, editor_url=template_editor_url,
                                          editor_html=template_editor_html, asset_reader=assets)
    _RUNTIME_BRIDGE.set_template_editor_window(template_editor)
    from hosts.daily_template_window import DailyTemplateWindow
    daily_template_window = DailyTemplateWindow(_RUNTIME_BRIDGE)
    _RUNTIME_BRIDGE.set_daily_template_window(daily_template_window)
    window.events.closing += template_editor.allow_main_close
    window.events.closed += template_editor.shutdown
    _RUNTIME.files.set_dialog(PyWebViewFileDialog(window))
    NativeHistoryMenu(window, url or "about:blank").bind()
    _RUNTIME.office.set_launcher(DesktopAppLauncher())
    _RUNTIME.office.set_printer(BrowserPdfPrinter())
    try:
        if getattr(sys, "frozen", False):
            cache = USER_DATA / "cache" / "webview2"
            cache.mkdir(parents=True, exist_ok=True)
            webview.start(gui="edgechromium", http_server=False, debug=False, private_mode=False, storage_path=str(cache))
        else:
            webview.start(debug=debug, http_server=False)
    finally:
        _RUNTIME_BRIDGE.set_template_editor_window(None)
        template_editor.shutdown()
        _RUNTIME_BRIDGE.set_daily_template_window(None)
        daily_template_window.shutdown()
        _RUNTIME.files.set_dialog(None)
        _RUNTIME.office.set_launcher(None)
        _RUNTIME.office.set_printer(None)


def build_application(*, resource_gateway=None, enable_ofes: bool = False,
                      interactive_ofes: bool = False) -> tuple[DocumentWorkspace, ContentRegistry, DocumentProtocolAPI, LocalResourceGateway]:
    """Composition root: the only Python place that knows all content layers."""

    from weavien.core.recovery import restore_workspace
    store = restore_workspace(USER_DATA / 'workspace-recovery.json')
    resources = resource_gateway if resource_gateway is not None else LocalResourceGateway()
    content_registry = ContentRegistry()
    from weavien.interfaces.product_api import DocumentAPI
    # Only export contributions belong in the host export registry. Other
    # plugin services (for example the local knowledge provider) remain owned
    # by PluginRuntime and must not be sent to the export-format registrar.
    def service_registrar(key, value):
        if key.startswith('export.'):
            return _RUNTIME.exports.registrar(key, value)
        return lambda: None

    kernel = WeavienKernel(store, content_registry=content_registry, registrars={'services': service_registrar},
                           plugin_settings_path=USER_DATA / 'plugin-settings.json')
    markdown = build_markdown_plugin(resource_resolver=resources)
    org = build_org_plugin()
    kernel.plugins.install_many((markdown, org))
    kernel.plugins.activate(markdown.manifest.id)
    kernel.plugins.activate(org.manifest.id)
    structure = FormatParserRouter(content_registry)
    presentation = PresentationService(structure, content_registry.presentation)
    interaction = InteractionService(structure, content_registry.interaction)
    workspace_status = build_workspace_status_plugin()
    official_document = build_official_document_plugin()
    # Built-in Agent tool remains available; instructional demo panels and
    # commands are not automatically installed in the public preview.
    from weavien.extensions.document_tools import create_plugin as create_document_tools
    document_tools = create_document_tools()
    export = build_export_plugin(_RUNTIME.office, _RUNTIME.exports)
    image_assets = build_image_assets_plugin()
    markdown_standardizer = MarkdownStandardizationService()
    markdown_standardization = build_markdown_standardization_plugin(markdown_standardizer)
    # The local knowledge library is part of the writing product.  Retrieval is
    # still local/read-only and local AI remains fully optional; deployments can
    # explicitly disable the index with WEAVIEN_ENABLE_RAG=0.
    rag_enabled = os.environ.get("WEAVIEN_ENABLE_RAG", "1").strip().lower() not in {"0", "false", "off", "no"}
    document_importer = WordImportService()
    rag_bridge = None
    rag_knowledge = None
    if rag_enabled:
        rag_bridge = RagBridge()
        note_space = NoteSpaceProvider(_RUNTIME)
        rag_knowledge = build_rag_knowledge_plugin(
            USER_DATA / "knowledge" / "knowledge.sqlite3", markdown_standardizer,
            notes_db_path=USER_DATA / "knowledge" / "notes-index.sqlite3", bridge=rag_bridge, note_space=note_space, document_importer=document_importer, imported_sources_dir=USER_DATA / "knowledge" / "sources",
        )
    document_import = build_document_import_plugin(document_importer)
    daily_workbench = build_daily_workbench_plugin()
    ai, official_ui, renderers = build_surface_plugins()
    # One ordered manifest list drives installation and activation; permissions
    # stay attached to each plugin rather than being inferred from its ID.
    plugin_specs = (
        (workspace_status, None),
        (document_tools, document_tools.manifest.permissions),
        (official_document, official_document.manifest.permissions),
        (export, ('command.register', 'service.register')),
        (image_assets, ('integration.register',)),
        (markdown_standardization, ('command.register', 'service.register')),
        (document_import, document_import.manifest.permissions),
        (daily_workbench, daily_workbench.manifest.permissions),
        (ai, None),
        (official_ui, None),
        (renderers, None),
    )
    if rag_knowledge is not None:
        plugin_specs += ((rag_knowledge, rag_knowledge.manifest.permissions),)
    kernel.plugins.install_many(plugin_specs)
    for plugin, _permissions in plugin_specs:
        if kernel.plugins.is_user_enabled(plugin.manifest.id):
            kernel.plugins.activate(plugin.manifest.id)
    # Resolve the registered type once at composition time. Both PDF preview
    # and DOCX export then use precisely the same plugin-owned interpretation.
    _RUNTIME.office.set_official_document_type(
        kernel.plugins.contribution('services', 'document-type.official'))
    _RUNTIME_BRIDGE.bind_readonly_agent(kernel.plugins, make_agent_document_verifier(kernel))
    _RUNTIME_BRIDGE.bind_rag(rag_bridge)  # None when retrieval is disabled
    product_api = DocumentAPI(store, kernel.documents, _RUNTIME.files)
    behavior = StaticBehaviorProvider(EditorBehavior(commit=CommitPolicy(CommitMode.DEBOUNCE, 120)))
    api = DocumentProtocolAPI(
        store=store,
        presentation=presentation,
        behavior=behavior,
        interaction=interaction,
        extensions=content_registry,
        product=product_api,
        product_extensions=kernel.plugins,
    )
    _RUNTIME_BRIDGE.bind_documents(api)
    # Stable startup owns no OFES runtime. The retained research entrypoints
    # opt in explicitly so `py app.py` keeps the mature product stack only.
    api.ofes_runtime = None
    _RUNTIME_BRIDGE.bind_capability_gateway(None)
    _RUNTIME_BRIDGE.bind_ofes(None)
    if enable_ofes:
        from weavien.ofes.weavien_adapters import build_weavien_ofes_runtime
        api.ofes_runtime = build_weavien_ofes_runtime(
            store, _RUNTIME.ai, _RUNTIME.files,
            workspace_root=lambda: _RUNTIME.workspace_directory() or None,
            daily_template_service=_RUNTIME_BRIDGE.daily_template_service,
            knowledge_service=rag_bridge, document_api=api,
            workspace_service=_RUNTIME, plugin_runtime=kernel.plugins,
            document_importer=document_importer, office_service=_RUNTIME.office,
            event_sink=_RUNTIME.events.emit,
            lease_journal_path=USER_DATA / "ofes" / "leases.sqlite3",
        )
        _RUNTIME_BRIDGE.bind_capability_gateway(api.ofes_runtime.gateway)
        from weavien.ofes.real_capabilities import build_real_workbench
        _RUNTIME_BRIDGE.bind_ofes(build_real_workbench(
            rag_bridge, _RUNTIME.ai, _RUNTIME.files,
            workspace_root=lambda: _RUNTIME.workspace_directory() or None,
            runtime=api.ofes_runtime,
            require_user_authorization=interactive_ofes,
        ))
    return store, content_registry, api, resources


def main() -> None:
    if getattr(sys, "frozen", False):
        import logging
        from logging.handlers import RotatingFileHandler
        logs = USER_DATA / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(logs / "weavien.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")])
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    args = parse_args()
    host_choice = getattr(args, "host", "legacy")
    if host_choice == "winforms":
        if args.transport != "http":
            raise ValueError("WinForms Host currently requires --transport http")
        if args.browser:
            raise ValueError("--browser cannot be combined with --host winforms")
        from hosts.p3_3_runtime import P3_3Runtime
        application_root = Path(__file__).resolve().parent
        isolated_data_root = os.environ.get("WEAVIEN_P3_3_DATA_DIR")
        runtime = P3_3Runtime(
            sys.modules[__name__],
            data_root=Path(isolated_data_root).resolve() if isolated_data_root else application_root / "data",
            enable_ofes=bool(args.ofes_lab or args.ofes_workbench),
            interactive_ofes=bool(args.ofes_workbench),
        )
        runtime.run()
        return
    if host_choice != "legacy":
        raise ValueError(f"unknown GUI Host selection: {host_choice}")
    ofes_lab = bool(getattr(args, "ofes_lab", False))
    ofes_workbench = bool(getattr(args, "ofes_workbench", False))
    if ofes_lab and ofes_workbench:
        raise ValueError("choose either --ofes-lab or --ofes-workbench")
    if args.transport == "bridge" and args.browser:
        raise ValueError("bridge transport requires desktop mode; remove --browser")
    if (ofes_lab or ofes_workbench) and (args.transport == "bridge" or args.browser):
        raise ValueError("OFES experiment workspaces require HTTP transport with the pywebview desktop host")
    gateway = None
    if args.transport == "bridge":
        from hosts.direct_bridge import InlineResourceGateway
        gateway = InlineResourceGateway(ROOT)
    _store, _extensions, api, resources = build_application(
        resource_gateway=gateway, enable_ofes=ofes_lab or ofes_workbench,
        interactive_ofes=ofes_workbench)
    _RUNTIME_BRIDGE.start_file_sync()
    from weavien.core.recovery import WorkspaceRecovery
    recovery = WorkspaceRecovery(_store, USER_DATA / 'workspace-recovery.json')
    recovery.start()
    server = None
    try:
        if args.transport == "bridge":
            from hosts.direct_bridge import DirectDocumentTransport
            bundle = ROOT / "public" / "bridge"
            main_html = (bundle / "main.html").read_text(encoding="utf-8")
            template_html = (bundle / "templates.html").read_text(encoding="utf-8")
            print("[Weavien] Direct host bridge: HTTP servers disabled")
            # HTML strings (not local file URLs) avoid pywebview's automatic
            # static-file HTTP server as well as our RuntimeServer.
            run_pywebview(None, debug=not args.no_debug, html=main_html,
                          direct_transport=DirectDocumentTransport(api.invoke),
                          template_editor_html=template_html)
        else:
            server = RuntimeServer(ROOT, api.invoke, resources=resources)
            server.start()
            launch_url = (server.ofes_lab_url if ofes_lab else
                          server.ofes_workbench_url if ofes_workbench else server.app_url)
            if args.browser:
                run_browser(launch_url, no_open=args.no_open)
            else:
                try:
                    run_pywebview(launch_url, debug=not args.no_debug,
                                  template_editor_url=server.template_editor_url)
                except ImportError:
                    if ofes_lab or ofes_workbench:
                        raise RuntimeError("OFES experiment workspaces require the pywebview desktop host")
                    if getattr(sys, "frozen", False):
                        raise
                    print("[Weavien] pywebview unavailable; falling back to browser shell")
                    run_browser(server.app_url, no_open=args.no_open)
    finally:
        if server is not None:
            server.stop()
        _RUNTIME_BRIDGE.stop_file_sync()
        _RUNTIME.ai.shutdown()
        api.close()
        recovery.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        if not getattr(sys, "frozen", False):
            raise
        import ctypes
        import logging
        logging.exception("Weavien startup failed")
        ctypes.windll.user32.MessageBoxW(None,
            f"Weavien 启动失败：{error}\n请确认已安装 Microsoft Edge WebView2 Runtime 和 .NET Framework 4.8。\n日志：{USER_DATA / 'logs' / 'weavien.log'}",
            f"Weavien v{BUILD_LABEL}", 0x10)
