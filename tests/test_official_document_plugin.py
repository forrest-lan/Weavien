"""Official document type is a PluginRuntime contribution, not an editor rule."""
import unittest
from pathlib import Path

from weavien.core.kernel import WeavienKernel
from weavien.core.workspace import DocumentWorkspace
from weavien.product_plugins.official_document import build_official_document_plugin


class OfficialDocumentPluginTests(unittest.TestCase):
    def test_manifest_contract(self):
        plugin = build_official_document_plugin()
        self.assertEqual(plugin.manifest.id, 'weavien.official-document')
        self.assertEqual(plugin.manifest.contributes.services, ('document-type.official',))

    def test_first_nonblank_line_and_source_unchanged(self):
        from weavien.product_plugins.official_resources.title import official_blocks_from_source
        source = '\n\n公文标题\n正文直接接续\n'
        original = source
        blocks = official_blocks_from_source(source)
        self.assertEqual(source, original)
        self.assertEqual(blocks[0].plain_text().strip(), '公文标题')
        self.assertTrue(blocks[0].data.get('official_title'))
        self.assertEqual(blocks[1].plain_text().strip(), '正文直接接续')

    def test_plugin_owns_layout_and_template(self):
        from weavien.product_plugins.official_resources import official_layout, official_template_path
        from services.export.official_layout import LAYOUT
        from docx import Document
        self.assertEqual(official_layout(), LAYOUT)
        self.assertTrue(official_template_path().is_file())
        self.assertTrue(Document(str(official_template_path())).sections)

    def test_check_command_is_owned_by_plugin_runtime_and_revision_guarded(self):
        source = "公文标题\n\n正文  ，结束"
        workspace = DocumentWorkspace(source)
        runtime = WeavienKernel(workspace).plugins
        plugin = build_official_document_plugin()
        runtime.install(plugin, grants=plugin.manifest.permissions)
        runtime.activate(plugin.manifest.id)

        result = runtime.run_command("official.check", "main", 0, [])

        self.assertTrue(result["ok"])
        self.assertEqual(result["offsetSpace"], "utf16")
        self.assertTrue(any(item["code"] == "space-before-punctuation" for item in result["issues"]))
        self.assertEqual(workspace.snapshot("main").text, source)
        with self.assertRaisesRegex(ValueError, "revision_mismatch"):
            runtime.run_command("official.check", "main", 1, [])

    def test_no_host_runtime_bypass_for_official_check(self):
        root = Path(__file__).resolve().parents[1]
        bridge = (root / "runtime/bridge.py").read_text(encoding="utf-8")
        host = (root / "runtime/host.py").read_text(encoding="utf-8")
        native = (root / "hosts/native_shell_api.py").read_text(encoding="utf-8")
        checker = (root / "js/plugins/official_document/checker.js").read_text(encoding="utf-8")
        self.assertNotIn("def official_check", bridge)
        self.assertNotIn("self.official", host)
        self.assertNotIn("def official_check", native)
        self.assertIn('runProductCommand("official.check"', checker)
        self.assertNotIn('runtime.call("official_check"', checker)

    def test_deprecated_review_plugin_factory_is_removed(self):
        from weavien.product_plugins import builtins
        self.assertFalse(hasattr(builtins, "build_official_review_plugin"))
