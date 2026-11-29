import sys
import types
import unittest
from unittest.mock import patch

from hosts.pywebview_host import PyWebViewFileDialog


class _ModernWebView(types.ModuleType):
    def __init__(self):
        super().__init__("webview")
        self.FileDialog = types.SimpleNamespace(OPEN=object(), SAVE=object(), FOLDER=object())
        self.legacy_accesses = []

    def __getattr__(self, name):
        if name.endswith("_DIALOG"):
            self.legacy_accesses.append(name)
            raise AssertionError(f"deprecated pywebview API accessed: {name}")
        raise AttributeError(name)


class PyWebViewDialogApiTests(unittest.TestCase):
    def test_prefers_current_file_dialog_api_without_touching_deprecated_constants(self):
        fake_webview = _ModernWebView()
        with patch.dict(sys.modules, {"webview": fake_webview}):
            self.assertIs(PyWebViewFileDialog._dialog_kind("OPEN"), fake_webview.FileDialog.OPEN)
            self.assertIs(PyWebViewFileDialog._dialog_kind("SAVE"), fake_webview.FileDialog.SAVE)
            self.assertIs(PyWebViewFileDialog._dialog_kind("FOLDER"), fake_webview.FileDialog.FOLDER)
        self.assertEqual(fake_webview.legacy_accesses, [])

    def test_word_and_pdf_import_picker_filters_are_windows_safe(self):
        # Windows pywebview rejects punctuation such as '/' in filter labels.
        import re
        from runtime.bridge import RuntimeBridge
        from unittest.mock import Mock

        class Files:
            def __init__(self):
                self.filters = []
            def choose_open_path(self, filters, initial_directory=None):
                self.filters.append(filters)
                return None

        files = Files()
        bridge = object.__new__(RuntimeBridge)
        bridge.host = Mock()
        bridge.host.files = files
        bridge.host.current_directory.return_value = None
        for fmt in ("word", "pdf"):
            self.assertTrue(bridge.choose_word_document(fmt)["cancelled"])
        self.assertEqual(len(files.filters), 2)
        for filters in files.filters:
            for item in filters:
                self.assertRegex(item, r"^[A-Za-z0-9 ]+ \(\*\.[A-Za-z0-9]+(?:;\*\.[A-Za-z0-9]+)*\)$|^[A-Za-z0-9 ]+ \(\*\.\*\)$")
        self.assertIn("*.docx;*.docm", files.filters[0][0])
        self.assertIn("*.pdf", files.filters[1][0])

    def test_falls_back_to_legacy_constant_when_current_api_is_unavailable(self):
        fake_webview = types.ModuleType("webview")
        fake_webview.OPEN_DIALOG = object()
        with patch.dict(sys.modules, {"webview": fake_webview}):
            self.assertIs(PyWebViewFileDialog._dialog_kind("OPEN"), fake_webview.OPEN_DIALOG)


if __name__ == "__main__":
    unittest.main()
