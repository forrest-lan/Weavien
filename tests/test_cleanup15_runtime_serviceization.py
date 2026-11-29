from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_bridge_is_composed_from_domain_services():
    bridge = (ROOT / "runtime/bridge.py").read_text(encoding="utf-8")
    for mixin in (
        "EventQueueMixin", "OFESMixin", "DailyBridgeMixin",
        "FileWorkspaceMixin", "HostServicesMixin", "RuntimeFileSyncMixin",
    ):
        assert mixin in bridge
    for module in ("events", "files", "daily", "ofes", "host", "file_sync"):
        assert (ROOT / f"runtime/services/{module}.py").is_file()


def test_real_entrypoint_binds_and_stops_python_file_sync():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "_RUNTIME_BRIDGE.bind_documents(api)" in app
    assert "_RUNTIME_BRIDGE.start_file_sync()" in app
    assert "_RUNTIME_BRIDGE.stop_file_sync()" in app


def test_template_editor_is_not_hidden_by_ai_panel_css():
    css = (ROOT / "css/ai.css").read_text(encoding="utf-8")
    assert ".ai-panel .ai-template-manager { display:none !important; }" in css
    assert ".ai-taskbar, .ai-sendbar [data-action=\"save-template\"], .ai-template-manager { display:none !important; }" not in css
    html = (ROOT / "template-editor.html").read_text(encoding="utf-8")
    assert ".wv-standalone .ai-template-manager{display:flex !important}" in html
    generated = (ROOT / "public/bridge/templates.html").read_text(encoding="utf-8")
    assert ".wv-standalone .ai-template-manager{display:flex !important}" in generated
