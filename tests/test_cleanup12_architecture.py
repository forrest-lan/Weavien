"""Architecture Cleanup 12 boundary contracts."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_official_frontend_is_plugin_owned():
    plugin_root = ROOT / "js" / "plugins" / "official_document"
    assert (plugin_root / "preview.js").is_file()
    assert (plugin_root / "checker.js").is_file()
    assert not (ROOT / "js" / "shell" / "official_preview.js").exists()
    assert not (ROOT / "js" / "shell" / "official_checker.js").exists()
    main = (ROOT / "js" / "main.js").read_text(encoding="utf-8")
    ai = (ROOT / "js" / "shell" / "ai_dialog.js").read_text(encoding="utf-8")
    assert './plugins/official_document/preview.js' in main
    assert '../plugins/official_document/checker.js' in ai


def test_official_title_authority_is_in_plugin_resources():
    canonical = ROOT / "weavien" / "product_plugins" / "official_resources" / "title.py"
    compatibility = ROOT / "services" / "export" / "official_title.py"
    assert "def official_blocks_from_source" in canonical.read_text(encoding="utf-8")
    forwarded = compatibility.read_text(encoding="utf-8")
    assert "def official_blocks_from_source" not in forwarded
    assert "official_resources.title import official_blocks_from_source" in forwarded


def test_official_check_has_one_product_route():
    checker = (ROOT / "js" / "plugins" / "official_document" / "checker.js").read_text(encoding="utf-8")
    bridge = (ROOT / "runtime" / "bridge.py").read_text(encoding="utf-8")
    host = (ROOT / "runtime" / "host.py").read_text(encoding="utf-8")
    native = (ROOT / "hosts" / "native_shell_api.py").read_text(encoding="utf-8")
    assert 'runProductCommand("official.check"' in checker
    assert 'runtime.call("official_check"' not in checker
    assert "def official_check" not in bridge
    assert "OfficialDocumentService" not in host
    assert "def official_check" not in native


def test_content_registry_is_not_a_second_lifecycle_manager():
    from weavien.core.content_registry import ContentRegistry

    for lifecycle_method in ("install", "activate", "deactivate", "dispose"):
        assert not hasattr(ContentRegistry, lifecycle_method)
