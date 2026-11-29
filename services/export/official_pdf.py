"""Self-contained official PDF preview from the same block model and layout contract as DOCX.

Uses ReportLab, not Word, WPS, or a browser print engine.  PDF and DOCX
share content and metrics, but native text engines can paginate differently.
"""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from .official_layout import LAYOUT


def render_official_pdf(blocks) -> bytes:
    try:
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Preformatted
    except ImportError as exc:
        raise RuntimeError('缺少 PDF 生成组件 reportlab：请运行 python -m pip install reportlab') from exc

    # CID font is bundled in ReportLab's PDF support, so no installed Chinese
    # typeface is required for the preview to render readable Chinese text.
    font = 'STSong-Light'
    try:
        pdfmetrics.getFont(font)
    except KeyError:
        pdfmetrics.registerFont(UnicodeCIDFont(font))

    mm = 72 / 25.4
    layout = LAYOUT
    width, height = (layout['page_width_mm'] * mm, layout['page_height_mm'] * mm)
    output = BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=(width, height),
        leftMargin=layout['left_margin_mm'] * mm,
        rightMargin=layout['right_margin_mm'] * mm,
        topMargin=layout['top_margin_mm'] * mm,
        bottomMargin=layout['bottom_margin_mm'] * mm,
        title='Weavien 公文分页预览',
        pageCompression=1,
    )
    size = float(layout['body_font_pt'])
    leading = float(layout['line_height_pt'])
    base = ParagraphStyle('OfficialBody', fontName=font, fontSize=size, leading=leading,
                          wordWrap='CJK', alignment=TA_LEFT, firstLineIndent=2*size,
                          spaceBefore=0, spaceAfter=0, allowWidows=0, allowOrphans=0)
    heading = ParagraphStyle('OfficialHeading', parent=base, firstLineIndent=0,
                             spaceBefore=leading*.25, spaceAfter=0)
    story = []
    for block in blocks:
        kind = str(getattr(block, 'kind', ''))
        plain = str(block.plain_text() if hasattr(block, 'plain_text') else getattr(block, 'text', ''))
        if kind in ('thematic-break', 'separator'):
            story.append(Spacer(1, leading*.5))
            continue
        if kind in ('code-block', 'mermaid'):
            story.append(Preformatted(plain or ' ', ParagraphStyle('Code', parent=base, fontSize=10, leading=16, firstLineIndent=0)))
            continue
        if kind == 'table':
            cells = getattr(block, 'rows', ()) or ()
            heads = getattr(block, 'headers', ()) or ()
            plain = '\n'.join(' | '.join(map(str, row)) for row in ((heads,) if heads else ()) + tuple(cells))
        if getattr(block, "data", {}).get("official_title"):
            style = ParagraphStyle("OfficialDocumentTitle", parent=heading,
                                   fontSize=22, alignment=1, firstLineIndent=0)
        elif kind == 'heading':
            # The DOCX writer uses distinct heading sizes; this preview uses
            # the same heading-size table, with CID font as a portable fallback.
            from .docx import _HEADING_SIZES
            level = max(1, min(6, int(getattr(block, 'level', 1) or 1)))
            style = ParagraphStyle('OfficialHeading' + str(level), parent=heading,
                                   fontSize=_HEADING_SIZES['official'][level])
        else:
            style = base
        if kind in ('list-item', 'list_item'):
            marker = getattr(block, 'marker', '') or '•'
            plain = f'{marker} {plain}'
        if not plain.strip():
            story.append(Spacer(1, leading))
        else:
            # Escape content rather than interpret untrusted note text as markup.
            story.append(Paragraph(escape(plain).replace('\n', '<br/>'), style))
    if not story:
        story.append(Paragraph(' ', base))
    doc.build(story)
    pdf = output.getvalue()
    if not pdf.startswith(b'%PDF-'):
        raise RuntimeError('PDF 预览生成失败')
    return pdf
