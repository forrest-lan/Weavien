import importlib.util
import tempfile
import unittest
from pathlib import Path

from docx import Document

from services.importer import WordImportService


@unittest.skipUnless(importlib.util.find_spec("markitdown"), "markitdown not installed")
class WordImportTests(unittest.TestCase):
    def test_docx_to_markdown_preserves_heading_table_and_basic_style(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.docx"
            document = Document()
            document.core_properties.title = "导入测试"
            document.add_heading("一、总体要求", level=1)
            paragraph = document.add_paragraph()
            bold = paragraph.add_run("加强")
            bold.bold = True
            paragraph.add_run("污染治理。")
            table = document.add_table(rows=2, cols=2)
            table.cell(0, 0).text = "项目"
            table.cell(0, 1).text = "内容"
            table.cell(1, 0).text = "责任"
            table.cell(1, 1).text = "部门"
            document.save(str(path))

            result = WordImportService().parse(path)

            self.assertIn("一、总体要求", result["markdown"])
            self.assertIn("加强", result["markdown"])
            self.assertIn("责任", result["markdown"])


class TextAndBatchImportTests(unittest.TestCase):
    def test_txt_and_markdown_preserve_source_text(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            text = root / "notes.txt"; text.write_text("第一行\n第二行\n", encoding="utf-8")
            markdown = root / "draft.md"; markdown.write_text("# 标题\n\n正文\n", encoding="utf-8")
            service = WordImportService()
            self.assertEqual(service.parse(text)["markdown"], "第一行\n第二行\n")
            self.assertEqual(service.parse(markdown)["markdown"], "# 标题\n\n正文\n")

    def test_batch_import_reports_partial_failures_without_losing_successes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = root / "one.md"; first.write_text("one", encoding="utf-8")
            second = root / "two.txt"; second.write_text("two", encoding="utf-8")
            result = WordImportService().parse_many([first, root / "missing.pdf", second])
            self.assertFalse(result["ok"])
            self.assertEqual(result["processed"], 2)
            self.assertEqual(result["failed"], 1)
            self.assertEqual([item["markdown"] for item in result["items"]], ["one", "two"])


if __name__ == "__main__":
    unittest.main()
