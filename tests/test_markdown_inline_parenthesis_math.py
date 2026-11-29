"""Inline LaTeX delimiters are Structure parsing, never Source mutation."""
import unittest
from weavien.extensions.markdown.parser import MarkdownStructureParser


class InlineParenMathTests(unittest.TestCase):
    def setUp(self):
        self.parser = MarkdownStructureParser()

    def math(self, source):
        return [n for n in self.parser.parse_inline(source) if n.type == 'math_inline']

    def test_chinese_list_item(self):
        text = r'\(\hat T_{\mathrm e}\)：电子动能项；'
        nodes = self.math(text)
        self.assertEqual(len(nodes), 1)
        node = nodes[0]
        self.assertEqual(node.attrs['tex'], r'\hat T_{\mathrm e}')
        start, end = node.attrs['contentRange']['from'], node.attrs['contentRange']['to']
        self.assertEqual(text[start:end], node.attrs['tex'])
        self.assertEqual(text[node.source.start:node.source.end], r'\(\hat T_{\mathrm e}\)')

    def test_mixed_delimiters(self):
        self.assertEqual([n.attrs['tex'] for n in self.math(r'$x$ 和 \(y+1\)')], ['x', 'y+1'])

    def test_escaped_and_unclosed_are_literals(self):
        self.assertFalse(self.math(r'\\(not math\)'))
        self.assertFalse(self.math(r'\(unclosed'))
        self.assertFalse(self.math(r'\(\)'))

    def test_code_span_protected(self):
        self.assertFalse(self.math(r'`\(x\)`'))


if __name__ == '__main__':
    unittest.main()
