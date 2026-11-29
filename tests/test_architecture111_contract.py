"""Guards against reintroducing competing plugin models and obsolete file menu routes."""
from pathlib import Path

from weavien.contracts import PluginCapability, PluginManifest
from weavien.core.plugin_runtime import Plugin, PluginRuntime
from weavien.extensions.markdown import build_markdown_plugin
from weavien.core.workspace import DocumentWorkspace
from weavien.core.kernel import WeavienKernel

ROOT = Path(__file__).resolve().parents[1]


def test_markdown_is_one_plugin_with_content_contributions():
    item = build_markdown_plugin()
    assert isinstance(item, Plugin)
    assert isinstance(item.manifest, PluginManifest)
    assert PluginCapability.STRUCTURE in item.manifest.capabilities
    host = WeavienKernel(DocumentWorkspace("hello")).plugins
    assert isinstance(host, PluginRuntime)
    host.install(item)
    host.activate(item.manifest.id)
    assert host.content.require_format_parser("markdown") is item.format_parsers[0][1]
    host.deactivate(item.manifest.id)


def test_no_duplicate_public_plugin_classes():
    from weavien import contracts
    import weavien.core.plugin_runtime as runtime
    assert not hasattr(contracts, "ExtensionBundle")
    assert not hasattr(runtime, "ExtensionPlugin")
    assert not hasattr(contracts, "ExtensionManifest")
    assert not (ROOT / "weavien/core/extensions.py").exists()
    assert not (ROOT / "weavien/contracts/extension.py").exists()


def test_import_menu_note_only_and_pdf_picker():
    menu = (ROOT / "js/main.js").read_text(encoding="utf-8")
    module = (ROOT / "js/plugins/word_import.js").read_text(encoding="utf-8")
    picker = (ROOT / "runtime/services/files.py").read_text(encoding="utf-8")
    assert 'label: "导入", children: importItems' in menu
    assert menu.index('label: "导入", children: importItems') < menu.index('label: "导出", children: exportItems')
    assert 'function runImport(format)' in menu
    assert 'wordImport.importToNote(format)' in menu
    assert '[Weavien import]' in menu
    assert "导入 Word/WPS 到知识库" not in menu
    assert "导入 PDF 到知识库" not in menu
    assert "importToKnowledge" not in module
    assert "runtime.call('choose_word_document', format)" in module
    assert '"PDF (*.pdf)"' in picker
    assert '"Text / Markdown (*.txt;*.md;*.markdown)"' in picker
    assert "document.import.text" in module
    assert "importPathsToNotes" in module
