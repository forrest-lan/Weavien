"""Startup-level single-window proof for Weavien 2.4.0.

These tests replace the pywebview transport with a recording double and run the
real launch path (app.main / app.run_pywebview). They assert that exactly one
top-level application window is created, that OFES entry points never create a
window, and that the browser is never opened implicitly.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

import app
from hosts.direct_bridge import DirectDocumentTransport


class Signal:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class FakeWindow:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.title = kwargs.get("title")
        self.url = kwargs.get("url")
        self.html = kwargs.get("html")
        self.js_api = kwargs.get("js_api")
        self.events = SimpleNamespace(closing=Signal(), closed=Signal(),
                                      before_show=Signal(), shown=Signal())


class FakeWebView(types.ModuleType):
    def __init__(self):
        super().__init__("webview")
        self.windows = []
        self.settings = {}
        self.starts = []

    def create_window(self, title=None, **kwargs):
        window = FakeWindow(title=title, **kwargs)
        self.windows.append(window)
        return window

    def start(self, **kwargs):
        self.starts.append(kwargs)


@pytest.fixture()
def launch(monkeypatch, tmp_path):
    from runtime import HostRuntime, RuntimeBridge
    host = HostRuntime(tmp_path / "user-data")
    bridge = RuntimeBridge(host)
    monkeypatch.setattr(app, "_RUNTIME", host)
    monkeypatch.setattr(app, "_RUNTIME_BRIDGE", bridge)
    fake = FakeWebView()
    monkeypatch.setitem(sys.modules, "webview", fake)
    opened = []
    monkeypatch.setattr(app.webbrowser, "open",
                        lambda *args, **kwargs: opened.append(args))
    return SimpleNamespace(host=host, bridge=bridge, webview=fake,
                           opened=opened, root=Path(app.__file__).resolve().parent)


def test_http_startup_creates_one_main_window_only(launch):
    app.run_pywebview("http://127.0.0.1:8765/", debug=False,
                      template_editor_url="http://127.0.0.1:8765/template-editor.html")
    assert len(launch.webview.windows) == 1
    window = launch.webview.windows[0]
    assert window.title == f"Weavien v{app.BUILD_LABEL}"
    assert window.url == "http://127.0.0.1:8765/"
    assert window.html is None
    assert window.js_api is not None
    assert launch.opened == []
    # The stable desktop must not expose the experimental OFES GUI.
    assert window.js_api.ofes_presentation().get('error') == 'ofes_runtime_unavailable'
    assert len(launch.webview.windows) == 1


def test_bridge_startup_creates_one_inline_window_and_no_browser(launch):
    bundle = launch.root / "public" / "bridge"
    main_html = (bundle / "main.html").read_text(encoding="utf-8")
    template_html = (bundle / "templates.html").read_text(encoding="utf-8")
    transport = DirectDocumentTransport(lambda method, args: {"ok": True})
    app.run_pywebview(None, debug=False, html=main_html,
                      direct_transport=transport,
                      template_editor_html=template_html)
    assert len(launch.webview.windows) == 1
    window = launch.webview.windows[0]
    assert window.url is None and window.html is main_html
    assert "__WEAVIEN_DIRECT_BRIDGE__=true" in window.html
    assert 'id="ofes-workspace"' not in main_html
    assert 'id="editor-workspace"' in main_html
    assert "OFESObserverWindow" not in main_html
    assert "open_ofes_observer_window" not in main_html
    assert launch.webview.starts and launch.webview.starts[0].get("http_server") is False
    assert launch.opened == []
    assert len(launch.webview.windows) == 1


def test_main_entry_bridge_mode_never_opens_a_second_surface(launch, monkeypatch):
    import weavien.core.recovery as recovery_module

    class FakeRecovery:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(recovery_module, "WorkspaceRecovery", FakeRecovery)
    api = SimpleNamespace(invoke=lambda method, args=None: {"ok": True},
                          close=lambda: None, ofes_runtime=None)
    monkeypatch.setattr(app, "build_application",
                        lambda **kwargs: (object(), None, api, None))
    monkeypatch.setattr(app, "parse_args", lambda: SimpleNamespace(
        transport="bridge", browser=False, no_debug=True, no_open=True,
        ofes_lab=False, ofes_workbench=False))
    app.main()
    assert len(launch.webview.windows) == 1
    assert launch.opened == []
    window = launch.webview.windows[0]
    assert window.html is not None
    assert "id=\"ofes-workspace\"" not in window.html
    # Template editor and daily template manager remain opt-in windows; the
    # startup path must not have created them.
    assert len(launch.webview.windows) == 1


def test_bridge_bundle_contains_the_same_single_window_markers(launch):
    bundle = launch.root / "public" / "bridge"
    main_html = (bundle / "main.html").read_text(encoding="utf-8")
    index_html = (launch.root / "index.html").read_text(encoding="utf-8")
    assert 'id="ofes-workspace"' not in index_html
    assert 'id="ofes-workspace"' not in main_html
    assert "window.open(" not in index_html
    assert 'id="close-ofes-workspace"' not in main_html
    # The generated page must not carry a stale observer entry.
    assert "ofes_observer" not in main_html.lower()
    assert "OFES 观察窗口" not in main_html
