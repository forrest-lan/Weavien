import unittest
from weavien.core.workspace import DocumentWorkspace
from weavien.extensions.markdown.parser import MarkdownStructureParser

class QuotedMarkdownTests(unittest.TestCase):
    def parse(self, source):
        return MarkdownStructureParser().parse(DocumentWorkspace(source).snapshot())

    def test_multiline_display_math_in_quote(self):
        src = '> **定义 5.1**\n> $$\n> X=N, \\qquad t=\\mathrm{add}_m.\n> $$\n> 因此\n'
        doc = self.parse(src)
        self.assertEqual([n.type for n in doc.nodes], ['blockquote', 'math_block', 'blockquote'])
        math = doc.nodes[1]
        self.assertEqual(math.attrs['tex'], r'X=N, \qquad t=\mathrm{add}_m.')
        self.assertEqual(src[math.source.start:math.source.end], '> $$\n> X=N, \\qquad t=\\mathrm{add}_m.\n> $$')
        self.assertTrue(math.attrs['quoted'])
        self.assertEqual(doc.nodes[0].children[0].type, 'strong')

    def test_bracket_and_single_line_quoted_math(self):
        self.assertEqual(self.parse('> \\[\n> E=mc^2\n> \\]').nodes[0].attrs['tex'], 'E=mc^2')
        self.assertEqual(self.parse('> $$E=mc^2$$').nodes[0].attrs['tex'], 'E=mc^2')

    def test_unclosed_quote_math_remains_source(self):
        doc = self.parse('> $$\n> E=mc^2\nregular text')
        self.assertEqual([n.type for n in doc.nodes], ['blockquote', 'blockquote', 'paragraph'])

    def test_quote_inline_formatting(self):
        doc = self.parse('> **strong** *em* `code` [link](https://example.org) $x^2$')
        children = list(doc.nodes[0].walk())
        kinds = {n.type for n in children}
        for required in ('strong', 'emphasis', 'code_inline', 'link', 'math_inline'):
            self.assertIn(required, kinds)

if __name__ == '__main__':
    unittest.main()
