"""Single source of official layout dimensions for DOCX and CSS projection."""
from __future__ import annotations

from weavien.product_plugins.official_resources import official_layout

LAYOUT = official_layout()


def official_css_contract() -> str:
    p = LAYOUT
    return ("/* GENERATED from weavien/product_plugins/official_resources/layout.json; do not edit by hand. */\n"
            ":root {\n"
            f"  --official-page-width: {p['page_width_mm']}mm;\n"
            f"  --official-page-height: {p['page_height_mm']}mm;\n"
            f"  --official-top-margin: {p['top_margin_mm']}mm;\n"
            f"  --official-bottom-margin: {p['bottom_margin_mm']}mm;\n"
            f"  --official-left-margin: {p['left_margin_mm']}mm;\n"
            f"  --official-right-margin: {p['right_margin_mm']}mm;\n"
            f"  --official-font-size: {p['body_font_pt']}pt;\n"
            f"  --official-line-height: {p['line_height_pt']}pt;\n"
            f"  --official-indent: {p['first_line_indent_em']}em;\n"
            "}\n")
