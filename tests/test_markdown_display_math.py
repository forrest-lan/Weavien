import unittest

from weavien.core.workspace import DocumentWorkspace
from weavien.extensions.markdown.parser import MarkdownStructureParser


class DisplayMathDelimiterTests(unittest.TestCase):
    def parse(self, source):
        snapshot = DocumentWorkspace(source).snapshot()
        return MarkdownStructureParser().parse(snapshot)

    def test_latex_bracket_delimiters_parse_multiline_display_math(self):
        source = "\\[\n\\hat H = \\hat T_{\\mathrm e}\n+\\hat T_{\\mathrm N}\n+\\hat V_{\\mathrm{Coulomb}}\n\\]\n"
        parsed = self.parse(source)
        self.assertEqual(len(parsed.nodes), 1)
        node = parsed.nodes[0]
        self.assertEqual(node.type, "math_block")
        self.assertEqual(
            node.attrs["tex"],
            "\\hat H = \\hat T_{\\mathrm e}\n+\\hat T_{\\mathrm N}\n+\\hat V_{\\mathrm{Coulomb}}",
        )
        self.assertEqual(source[node.source.start:node.source.end], source.rstrip("\n"))
        self.assertEqual(source[node.attrs["contentRange"]["from"]:node.attrs["contentRange"]["to"]], node.attrs["tex"])

    def test_latex_bracket_delimiters_parse_single_line_display_math(self):
        parsed = self.parse(r"\[E=mc^2\]")
        self.assertEqual(len(parsed.nodes), 1)
        self.assertEqual(parsed.nodes[0].type, "math_block")
        self.assertEqual(parsed.nodes[0].attrs["tex"], "E=mc^2")

    def test_unclosed_latex_bracket_delimiter_is_not_consumed_as_math(self):
        source = "\\[\nE=mc^2\n"
        parsed = self.parse(source)
        self.assertNotEqual(parsed.nodes[0].type, "math_block")
        self.assertEqual(parsed.nodes[0].source.start, 0)

    def test_existing_dollar_display_math_still_works(self):
        parsed = self.parse("$$\nE=mc^2\n$$")
        self.assertEqual(len(parsed.nodes), 1)
        self.assertEqual(parsed.nodes[0].type, "math_block")
        self.assertEqual(parsed.nodes[0].attrs["tex"], "E=mc^2")

    def test_indented_single_line_math_preserves_source_ranges(self):
        for source in ("    $$ u = b $$", ">     $$ u = b $$"):
            with self.subTest(source=source):
                node = self.parse(source).nodes[0]
                self.assertEqual(node.type, "math_block")
                self.assertEqual(node.attrs["tex"].strip(), "u = b")
                self.assertEqual(source[node.source.start:node.source.end], source)


if __name__ == "__main__":
    unittest.main()
