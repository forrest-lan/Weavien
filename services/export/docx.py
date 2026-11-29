"""Word/WPS DOCX renderer for exports.

Like the HTML channel this renders *preview format*: the block model produced by
``services.export.blocks``, never a regex scan of Markdown lines.  Code fences
become one shaded paragraph per source line with per-token run colours taken
from the shared ``highlight`` vocabulary, so highlighting is identical to the
printable HTML/PDF channel.
"""

from __future__ import annotations

from pathlib import Path
import re

from .blocks import Block, InlineRun
from .official_layout import LAYOUT
from weavien.product_plugins.official_resources import official_template_path
from .theme import (
    HIGHLIGHT,
    WORD_MONO_FONT,
    WORD_PROSE_FONT,
    resolve_theme,
    theme_name,
)

_CODE_SIZE = 9.5
_OFFICIAL_BODY = 16.0
_COMFORT_BODY = 11.0

_HEADING_SIZES = {
    "official": {1: 22.0, 2: 20.0, 3: 18.0, 4: 17.0, 5: 16.0, 6: 16.0},
    "comfortable": {1: 18.0, 2: 15.0, 3: 13.0, 4: 12.0, 5: 11.5, 6: 11.0},
}

# ``w:pPr`` children are order-fixed by the OOXML schema (CT_PPr): these are the
# elements that must follow ``w:shd`` so it can be inserted in schema order
# instead of raw-appended after ``w:ind``/``w:jc``.
_PPR_AFTER_SHD = (
    "w:tabs",
    "w:suppressAutoHyphens",
    "w:kinsoku",
    "w:wordWrap",
    "w:overflowPunct",
    "w:topLinePunct",
    "w:autoSpaceDE",
    "w:autoSpaceDN",
    "w:bidi",
    "w:adjustRightInd",
    "w:snapToGrid",
    "w:spacing",
    "w:ind",
    "w:contextualSpacing",
    "w:mirrorIndents",
    "w:suppressOverlap",
    "w:jc",
    "w:textDirection",
    "w:textAlignment",
    "w:textboxTightWrap",
    "w:outlineLvl",
    "w:divId",
    "w:cnfStyle",
    "w:rPr",
    "w:sectPr",
    "w:pPrChange",
)

# ``w:pBdr`` precedes ``w:shd`` as well.
_PPR_AFTER_PBDR = ("w:shd",) + _PPR_AFTER_SHD

# ``w:rPr`` is order-fixed too: ``w:shd`` follows the font/colour/size elements
# and precedes these.
_RPR_AFTER_SHD = (
    "w:fitText",
    "w:vertAlign",
    "w:rtl",
    "w:cs",
    "w:em",
    "w:lang",
    "w:eastAsianLayout",
    "w:specVanish",
    "w:oMath",
)


def render_docx(blocks, target_path, *, theme: str = "light", style: str = "official", source_path: str | None = None) -> None:
    """Write the block model to ``target_path`` as a real Word document."""

    from docx import Document

    official = str(style or "").strip().lower() == "official"
    palette = resolve_theme(theme_name(theme))
    if official:
        template = official_template_path()
        doc = Document(str(template))
    else:
        doc = Document()
        _configure_document(doc, False, palette)

    renderer = _Renderer(doc, palette, official)
    renderer.image_source_path = source_path
    renderer.prepare(list(blocks or []))
    for block in list(blocks or []):
        try:
            renderer.render(block)
        except (FileNotFoundError, ValueError, RuntimeError):
            raise  # Do not silently deliver Word documents with omitted images.
        except Exception:  # noqa: BLE001 - one bad non-image block must not lose the export
            renderer.fallback(block)

    Path(target_path).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(target_path))


# ------------------------------------------------------------------ document setup


def _configure_document(doc, official: bool, palette: dict[str, str]) -> None:
    from docx.enum.text import WD_LINE_SPACING
    from docx.shared import Cm, Mm, Pt

    body_font = LAYOUT["body_font"] if official else WORD_PROSE_FONT
    body_size = LAYOUT["body_font_pt"] if official else _COMFORT_BODY

    normal = doc.styles["Normal"]
    normal.font.name = body_font
    normal.font.size = Pt(body_size)
    _east_asian(normal, body_font)
    if official:
        # GB/T 9704 fixed 28pt line spacing, matching css/official.css line-height.
        normal.paragraph_format.line_spacing = Pt(LAYOUT["line_height_pt"])
        normal.paragraph_format.first_line_indent = Pt(2 * LAYOUT["body_font_pt"])
        normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    else:
        normal.paragraph_format.line_spacing = 1.5

    section = doc.sections[0]
    section.page_width = Mm(LAYOUT["page_width_mm"]) if official else Cm(21.0)
    section.page_height = Mm(LAYOUT["page_height_mm"]) if official else Cm(29.7)
    if official:
        # Same geometry as .official-paper padding in css/official.css.
        section.top_margin = Mm(LAYOUT["top_margin_mm"])
        section.right_margin = Mm(LAYOUT["right_margin_mm"])
        section.bottom_margin = Mm(LAYOUT["bottom_margin_mm"])
        section.left_margin = Mm(LAYOUT["left_margin_mm"])
    else:
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.2)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.2)


def _east_asian(style, font_name: str) -> None:
    from docx.oxml.ns import qn

    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        from docx.oxml import OxmlElement

        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)


# -------------------------------------------------------------------- primitives


def _rgb(value: str):
    from docx.shared import RGBColor

    text = str(value or "").lstrip("#").upper()
    if len(text) != 6:
        return None
    try:
        return RGBColor.from_string(text)
    except Exception:  # noqa: BLE001
        return None


def _style_run(run, font: str, size: float, color: str | None = None, *, bold=False, italic=False, strike=False) -> None:
    from docx.oxml.ns import qn
    from docx.shared import Pt

    run.font.name = font
    run.font.size = Pt(float(size))
    run.font.bold = bool(bold)
    run.font.italic = bool(italic)
    run.font.strike = bool(strike)
    rgb = _rgb(color) if color else None
    if rgb is not None:
        run.font.color.rgb = rgb
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        from docx.oxml import OxmlElement

        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), font)
    rfonts.set(qn("w:hAnsi"), font)
    rfonts.set(qn("w:eastAsia"), font)


def _shade_paragraph(paragraph, fill: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ppr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), str(fill).lstrip("#"))
    ppr.insert_element_before(shd, *_PPR_AFTER_SHD)


def _shade_run(run, fill: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    rpr = run._element.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), str(fill).lstrip("#"))
    rpr.insert_element_before(shd, *_RPR_AFTER_SHD)


def _paragraph_border(paragraph, *, left: str | None = None, bottom: str | None = None, color: str = "auto", sz: int = 12) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ppr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    for edge, active in (("left", left), ("bottom", bottom)):
        if not active:
            continue
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(sz))
        element.set(qn("w:space"), "6")
        element.set(qn("w:color"), str(color).lstrip("#"))
        pbdr.append(element)
    ppr.insert_element_before(pbdr, *_PPR_AFTER_PBDR)


def _shade_cell(cell, fill: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), str(fill).lstrip("#"))
    tcpr.append(shd)


# ---------------------------------------------------------------------- renderer


class _Renderer:
    def __init__(self, doc, palette: dict[str, str], official: bool) -> None:
        self.doc = doc
        self.palette = palette
        self.official = official
        self.body_font = LAYOUT["body_font"] if official else WORD_PROSE_FONT
        self.body_size = LAYOUT["body_font_pt"] if official else _COMFORT_BODY
        self.heading_sizes = _HEADING_SIZES["official" if official else "comfortable"]
        self._official_title_used = False
        self._attachment_section = False
        self._signature_ids: set[int] = set()
        self._date_ids: set[int] = set()
        self._recipient_ids: set[int] = set()
        self._combined_terminal: dict[int, tuple[str, str]] = {}

    def prepare(self, blocks) -> None:
        """Identify the terminal signature without changing the source text.

        Recognition is deliberately conservative: a terminal Chinese date plus
        a short immediately preceding issuer line. Ambiguous content remains body.
        """
        if not self.official:
            return
        candidates = [b for b in blocks if b.kind in ("paragraph", "heading") and b.plain_text().strip()]
        if not candidates:
            return
        # In a standard notice, the first non-empty paragraph immediately
        # following the main title is the recipient when it ends in a colon.
        # Do not classify arbitrary later paragraphs ending with a colon.
        title_index = next((i for i, b in enumerate(blocks)
                            if b.kind == "heading" and b.plain_text().strip()
                            and not re.match(r"^(?:[一二三四五六七八九十]+[、.]|[（(][一二三四五六七八九十]+[）)]|\d+[.]|[（(]\d+[）)])", b.plain_text().strip())), None)
        if title_index is not None:
            for candidate in blocks[title_index + 1:]:
                value = candidate.plain_text().strip()
                if not value:
                    continue
                if candidate.kind == "paragraph" and value.endswith(("：", ":")) \
                        and len(value) <= 120 and not value.startswith(("附件：", "附件:")):
                    self._recipient_ids.add(id(candidate))
                break
        last = candidates[-1]
        # Markdown soft breaks may preserve signature and date in one block.
        # Split only the final block when it consists of exactly these two lines.
        lines = [line.strip() for line in last.plain_text().splitlines() if line.strip()]
        if len(lines) == 2 and self._is_issuer(lines[0]) and self._is_official_date(lines[1]):
            self._combined_terminal[id(last)] = (lines[0], lines[1])
            return
        date = last.plain_text().strip()
        if not self._is_official_date(date):
            return
        self._date_ids.add(id(last))
        if len(candidates) >= 2:
            issuer = candidates[-2]
            name = issuer.plain_text().strip()
            if self._is_issuer(name):
                self._signature_ids.add(id(issuer))

    @staticmethod
    def _is_official_date(value: str) -> bool:
        return bool(re.fullmatch(r"(?:19|20)\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日", value))

    @staticmethod
    def _is_issuer(value: str) -> bool:
        return (2 <= len(value) <= 40 and not value.startswith("附件")
                and bool(re.search(r"(?:委员会|人民政府|办公室|管理局|生态环境局|局|厅|部|院|中心|公司|单位)$", value)))

    def _render_terminal(self, block: Block) -> bool:
        pair = self._combined_terminal.get(id(block))
        if pair is None:
            return False
        for value, style in zip(pair, ("Weavien Official Signature", "Weavien Official Date")):
            paragraph = self._new(style)
            self._runs_official(paragraph, (InlineRun(text=value),))
        return True

    def _official_block_style(self, block, value: str, *, heading: bool = False) -> str:
        if getattr(block, "data", {}).get("official_title"):
            self._official_title_used = True
            return "Weavien Official Title"
        if id(block) in self._recipient_ids:
            return "Weavien Official Recipient"
        if id(block) in self._date_ids:
            return "Weavien Official Date"
        if id(block) in self._signature_ids:
            return "Weavien Official Signature"
        if re.match(r"^附件\s*[:：]", value):
            self._attachment_section = True
            return "Weavien Official Attachment"
        if self._attachment_section:
            if re.match(r"^\s*(?:\d+[.．、]|[（(]\d+[）)])\s*", value):
                return "Weavien Official Attachment"
            self._attachment_section = False
        return self._official_style_for(value, heading=heading)

    # ---------------------------------------------------------------- dispatch

    def render(self, block: Block) -> None:
        handler = getattr(self, f"_block_{block.kind.replace('-', '_')}", None)
        if handler is None:
            self._paragraph(block.text or block.plain_text())
            return
        handler(block)

    def fallback(self, block: Block) -> None:
        try:
            self._paragraph(block.text or block.plain_text())
        except Exception:  # noqa: BLE001
            pass

    # ----------------------------------------------------------------- helpers

    def _new(self, style: str | None = None):
        if not style:
            return self.doc.add_paragraph()
        try:
            return self.doc.add_paragraph(style=style)
        except Exception:  # noqa: BLE001
            return self.doc.add_paragraph()

    def _paragraph(self, text: str) -> None:
        paragraph = self._new("Weavien Official Body" if self.official else None)
        run = paragraph.add_run(str(text or ""))
        _style_run(run, self.body_font, self.body_size, self.palette["text"])

    def _runs(self, paragraph, runs) -> None:
        for run in runs or ():
            self._run(paragraph, run)

    def _run(self, paragraph, run: InlineRun) -> None:
        if run.kind == "image":
            self._image(Block(kind="image", src=run.image_src, alt=run.image_alt))
            return
        if run.kind == "math":
            text = f"${run.text}$"
            element = paragraph.add_run(text)
            _style_run(element, WORD_MONO_FONT, _CODE_SIZE, HIGHLIGHT.get("number"))
            return
        if run.kind == "footnote":
            element = paragraph.add_run(f"[^{run.label or run.text}]")
            _style_run(element, self.body_font, self.body_size * 0.75, self.palette["link"])
            return

        element = paragraph.add_run(run.text)
        if run.code:
            _style_run(element, WORD_MONO_FONT, self.body_size * 0.94, self.palette["inline_code_text"])
            _shade_run(element, self.palette["inline_code_bg"])
        else:
            _style_run(
                element,
                self.body_font,
                self.body_size,
                self.palette["link"] if run.link_href else self.palette["text"],
                bold=run.bold,
                italic=run.italic,
                strike=run.strike,
            )
        if run.link_href:
            element.font.underline = True

    def _official_style_for(self, text: str, *, heading: bool = False) -> str:
        value = str(text or "").strip()
        if re.match(r"^[一二三四五六七八九十百]+[、．.]", value):
            return "Weavien Official Level 1"
        if re.match(r"^[（(][一二三四五六七八九十]+[）)]", value):
            return "Weavien Official Level 2"
        if re.match(r"^\d+[.．、]", value):
            return "Weavien Official Level 3"
        if re.match(r"^[（(]\d+[）)]", value):
            return "Weavien Official Level 4"
        if heading and not self._official_title_used:
            self._official_title_used = True
            return "Weavien Official Title"
        return "Weavien Official Body"

    # ------------------------------------------------------------------ blocks

    def _block_heading(self, block: Block) -> None:
        if self.official:
            value = block.text or "".join(r.text for r in block.runs or ())
            style = self._official_block_style(block, value, heading=True)
            paragraph = self._new(style)
            # The template, rather than Heading N, owns the typography.
            self._runs_official(paragraph, block.runs or (InlineRun(text=value),))
            return
        level = max(1, min(6, block.level or 1))
        paragraph = self._new(f"Heading {level}")
        size = self.heading_sizes.get(level, self.body_size)
        color = self.palette.get(f"h{level}") or self.palette["heading"]
        for run in block.runs or (InlineRun(text=block.text),):
            element = paragraph.add_run(run.text)
            _style_run(element, self.body_font, size, color, bold=True, italic=run.italic, strike=run.strike)

    def _runs_official(self, paragraph, runs) -> None:
        for item in runs or ():
            if item.kind == "image":
                self._image(Block(kind="image", src=item.image_src, alt=item.image_alt))
                if item.image_alt:
                    from docx.enum.text import WD_ALIGN_PARAGRAPH
                    caption = self._new()
                    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    caption.add_run(item.image_alt)
                continue
            if item.kind == "math":
                element = paragraph.add_run(item.text)
            else:
                element = paragraph.add_run(item.text)
            # Keep template typography; set only inline semantic emphasis.
            if item.bold: element.bold = True
            if item.italic: element.italic = True

    def _block_paragraph(self, block: Block) -> None:
        if self.official and self._render_terminal(block):
            return
        if self.official:
            value = block.text or "".join(r.text for r in block.runs or ())
            paragraph = self._new(self._official_block_style(block, value))
            self._runs_official(paragraph, block.runs or (InlineRun(text=value),))
        else:
            paragraph = self._new()
            self._runs(paragraph, block.runs)

    def _block_list_item(self, block: Block) -> None:
        self._list_item(block, depth=0)

    def _list_item(self, block: Block, depth: int) -> None:
        if self.official:
            attachment = self._attachment_section and block.ordered
            paragraph = self._new("Weavien Official Attachment" if attachment else ("Weavien Official Level 3" if block.ordered and depth == 0 else "Weavien Official Body"))
            # Never allow Word's List Number or List Bullet to synthesize numbering.
            # List markers must be derived from the source rather than mutable Word lists.
            marker = str(block.marker or ("1." if block.ordered else "•")) + " "
            paragraph.add_run(marker)
            self._runs_official(paragraph, block.runs or (InlineRun(text=block.text),))
        else:
            if block.ordered:
                style = "List Number" if depth == 0 else f"List Number {min(depth + 1, 3)}"
            else:
                style = "List Bullet" if depth == 0 else f"List Bullet {min(depth + 1, 3)}"
            paragraph = self._new(style)
            if block.checked is not None:
                marker = "☑ " if block.checked else "☐ "
                element = paragraph.add_run(marker)
                _style_run(element, self.body_font, self.body_size, self.palette["text"])
            self._runs(paragraph, block.runs)
        for child in block.children or ():
            self._list_item(child, depth + 1)

    def _block_blockquote(self, block: Block) -> None:
        paragraph = self._new()
        from docx.shared import Cm

        paragraph.paragraph_format.left_indent = Cm(0.75)
        _paragraph_border(paragraph, left="single", color=self.palette["quote_bar"], sz=18)
        for run in block.runs or ():
            element = paragraph.add_run(run.text)
            _style_run(
                element,
                self.body_font,
                self.body_size,
                self.palette["quote_text"],
                bold=run.bold,
                italic=run.italic,
                strike=run.strike,
            )

    def _block_callout(self, block: Block) -> None:
        paragraph = self._new()
        _shade_paragraph(paragraph, self.palette["callout_bg"])
        _paragraph_border(paragraph, left="single", color=self.palette["callout_bar"], sz=18)
        title = block.title or block.variant
        if title:
            element = paragraph.add_run(f"{title}  ")
            _style_run(element, self.body_font, self.body_size, self.palette["heading"], bold=True)
        lines = (block.text or "").split("\n")
        body = paragraph.add_run(lines[0])
        _style_run(body, self.body_font, self.body_size, self.palette["text"])
        if len(lines) > 1:
            # ``block.text`` is already the whole body: emit the remaining lines
            # as real Word line breaks instead of re-appending their text.
            element = paragraph.add_run()
            _style_run(element, self.body_font, self.body_size, self.palette["text"])
            for extra in lines[1:]:
                element.add_break()
                element.add_text(extra)

    def _block_thematic_break(self, block: Block) -> None:
        paragraph = self._new()
        _paragraph_border(paragraph, bottom="single", color=self.palette["border"], sz=8)

    def _block_code_block(self, block: Block) -> None:
        for line in block.code_lines or ():
            paragraph = self._new()
            _shade_paragraph(paragraph, self.palette["code_bg"])
            paragraph.paragraph_format.space_before = 0
            paragraph.paragraph_format.space_after = 0
            if not line:
                element = paragraph.add_run(" ")
                _style_run(element, WORD_MONO_FONT, _CODE_SIZE, self.palette["code_text"])
                continue
            for token in line:
                element = paragraph.add_run(token.text)
                color = HIGHLIGHT.get(token.kind) or self.palette["code_text"]
                _style_run(element, WORD_MONO_FONT, _CODE_SIZE, color)

    def _block_mermaid(self, block: Block) -> None:
        self._block_code_block(block)

    def _block_math(self, block: Block) -> None:
        paragraph = self._new()
        _shade_paragraph(paragraph, self.palette["code_bg"])
        element = paragraph.add_run(block.tex or block.text)
        _style_run(element, WORD_MONO_FONT, self.body_size, self.palette["code_text"])

    def _block_image(self, block: Block) -> None:
        self._image(block)
        if block.alt:
            caption = self._new()
            element = caption.add_run(block.alt)
            _style_run(element, self.body_font, self.body_size * 0.85, self.palette["muted"])

    def _image(self, block: Block) -> None:
        from docx.shared import Cm
        from io import BytesIO
        from .image_embed import image_bytes_for_word

        data, suffix = image_bytes_for_word(block.src, getattr(self, "image_source_path", None))
        if suffix == ".svg":
            from .image_embed import svg_png_for_word
            data = svg_png_for_word(data, block.src, getattr(self, "image_source_path", None))
        try:
            self.doc.add_picture(BytesIO(data), width=Cm(14.0))
        except Exception as exc:
            raise ValueError(f"Word 图片嵌入失败：{block.src}（{exc}）") from exc

    def _block_table(self, block: Block) -> None:
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        columns = max(1, len(block.headers), max((len(row) for row in block.rows), default=0))
        table = self.doc.add_table(rows=1, cols=columns)
        try:
            table.style = "Table Grid"
        except Exception:  # noqa: BLE001
            pass

        header_cells = table.rows[0].cells
        for index in range(columns):
            cell = header_cells[index]
            text = block.headers[index] if index < len(block.headers) else ""
            cell.text = ""
            paragraph = cell.paragraphs[0]
            element = paragraph.add_run(text)
            _style_run(element, self.body_font, self.body_size, self.palette["heading"], bold=True)
            _shade_cell(cell, self.palette["table_head_bg"])
            _align_paragraph(paragraph, _alignment(block.alignments, index))

        for row_index, row in enumerate(block.rows):
            cells = table.add_row().cells
            for index in range(columns):
                cell = cells[index]
                text = row[index] if index < len(row) else ""
                cell.text = ""
                paragraph = cell.paragraphs[0]
                element = paragraph.add_run(text)
                _style_run(element, self.body_font, self.body_size, self.palette["text"])
                if row_index % 2 == 1:
                    _shade_cell(cell, self.palette["zebra"])
                _align_paragraph(paragraph, _alignment(block.alignments, index))

    def _block_mindmap(self, block: Block) -> None:
        self._tree(block.tree, depth=0)

    def _tree(self, node, depth: int) -> None:
        if not isinstance(node, dict):
            return
        children = node.get("children") or []
        if node.get("virtual"):
            for child in children:
                self._tree(child, depth)
            return
        paragraph = self._new("List Bullet" if depth == 0 else f"List Bullet {min(depth + 1, 3)}")
        element = paragraph.add_run(str(node.get("label") or ""))
        _style_run(element, self.body_font, self.body_size, self.palette["text"])
        for child in children:
            self._tree(child, depth + 1)

    def _block_footnote_definition(self, block: Block) -> None:
        paragraph = self._new()
        if block.label:
            element = paragraph.add_run(f"[^{block.label}] ")
            _style_run(element, self.body_font, self.body_size, self.palette["link"])
        self._runs(paragraph, block.runs or (InlineRun(text=block.text),))

    def _block_link_definition(self, block: Block) -> None:
        paragraph = self._new()
        element = paragraph.add_run(f"[{block.label}]: {block.href}")
        _style_run(element, self.body_font, self.body_size, self.palette["muted"])


# ----------------------------------------------------------------------- helpers


def _alignment(alignments, index: int) -> str:
    if index < len(alignments or ()):
        value = str(alignments[index]).lower()
        if value in ("center", "right", "left"):
            return value
    return ""


def _align_paragraph(paragraph, alignment: str) -> None:
    if not alignment:
        return
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    mapping = {
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "left": WD_ALIGN_PARAGRAPH.LEFT,
    }
    paragraph.alignment = mapping.get(alignment, WD_ALIGN_PARAGRAPH.LEFT)




__all__ = ["render_docx"]
