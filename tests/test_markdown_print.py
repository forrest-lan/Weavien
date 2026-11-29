import unittest
from pathlib import Path
from runtime.files import FileSystemService
from runtime.office import OfficeExportService

ROOT = Path(__file__).resolve().parents[1]

class MarkdownPrintTests(unittest.TestCase):
    def test_print_uses_existing_html_document_model(self):
        result = OfficeExportService(FileSystemService()).render_print_html(
            '# 标题\n\n**摘要：** 粗体。\n\n$$\nN \\times N\n$$', '演示')
        self.assertTrue(result['ok'])
        html = result['html']
        self.assertIn('<strong>摘要：</strong>', html)
        self.assertIn('<h1', html)
        self.assertIn('class="block math"', html)
        self.assertNotIn('official-preview-panel', html)
        self.assertNotIn('document-tab-list', html)

    def test_menu_receives_markdown_printer_dependency(self):
        import re
        main = (ROOT / 'js/main.js').read_text(encoding='utf-8')
        self.assertRegex(main, r'function installMenus\(\{[^}]*\bmarkdownPrinter\b')
        self.assertRegex(main, r'installMenus\(\{[^}]*\bmarkdownPrinter\b')
        self.assertRegex(main, r'const markdownPrinter = createMarkdownPrinter\(')

    def test_print_action_does_not_invoke_official_preview(self):
        main = (ROOT / 'js/main.js').read_text(encoding='utf-8')
        self.assertIn('action: () => void markdownPrinter.print()', main)
        self.assertNotIn('action: () => void official.print()', main)
        printer = (ROOT / 'js/shell/markdown_printer.js').read_text(encoding='utf-8')
        self.assertIn('render_print_html', printer)
        self.assertIn('cachedMathML', printer)

if __name__ == '__main__':
    unittest.main()
