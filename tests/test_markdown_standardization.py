import unittest
from services.markdown_standardization import MarkdownStandardizationService


class MarkdownStandardizationTests(unittest.TestCase):
    def setUp(self):
        self.service = MarkdownStandardizationService()

    def test_normalizes_newlines_bom_and_excess_blank_lines(self):
        source = "\ufeff# 标题  \r\n\r\n\r\n\r\n正文\u200b\r\n"
        result = self.service.normalize(source)
        self.assertEqual(result.markdown, "# 标题\n\n正文\n")
        self.assertTrue(result.changed)

    def test_preserves_code_fence_contents_and_markdown_hard_break(self):
        source = "# 标题  \n\n正文  \n\n```py  \nprint('x')  \n```\n"
        result = self.service.normalize(source)
        self.assertIn("正文  \n", result.markdown)
        self.assertIn("```py  \nprint('x')  \n```", result.markdown)

    def test_empty_content_stays_empty(self):
        self.assertEqual(self.service.normalize(" \r\n \n").markdown, "")

    def test_standardizer_does_not_claim_to_convert_binary_documents(self):
        with self.assertRaises(TypeError):
            self.service.normalize(b"%PDF-binary")
