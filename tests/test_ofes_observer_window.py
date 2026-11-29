from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_ofes_native_child_window_host_is_removed():
    assert not (ROOT / "hosts" / "ofes_observer_window.py").exists()


def test_main_pywebview_composition_creates_no_ofes_child_window():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert source.count("webview.create_window(") == 1
    assert "OFESObserverWindow" not in source
    assert "set_ofes_observer_window" not in source


def test_native_transport_has_no_ofes_window_lifecycle_api():
    native = (ROOT / "hosts" / "native_shell_api.py").read_text(encoding="utf-8")
    bridge = (ROOT / "runtime" / "bridge.py").read_text(encoding="utf-8")
    assert "open_ofes_observer_window" not in native
    assert "open_ofes_observer_window" not in bridge
    assert "set_ofes_observer_window" not in bridge
