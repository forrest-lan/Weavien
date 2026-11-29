"""Self-contained printable HTML renderer for exports.

The output is one complete document: no external stylesheet, no external font,
no executable content.  It is both the browser-mode HTML export and the source
that the headless print-to-PDF host converts, so the two channels can never
drift apart.
"""

from __future__ import annotations

import html as _htmllib
from urllib.parse import urlsplit

from weavien.extensions.markdown.parser import MarkdownStructureParser

from .blocks import Block, InlineRun
from .highlight import Token, TOKEN_KINDS
from .theme import font_stack, resolve_theme, MONO_FONTS, PROSE_FONTS


def _esc(value: object) -> str:
    return _htmllib.escape(str(value if value is not None else ""), quote=False)


def _attr(value: object) -> str:
    return _htmllib.escape(str(value if value is not None else ""), quote=True)


def _safe_href(value: object) -> str:
    """Safe navigation schemes only; printable HTML must not execute content."""
    raw = str(value or "").strip()
    if not raw or any(ord(char) < 32 for char in raw):
        return ""
    try:
        parts = urlsplit(raw)
        if parts.scheme.lower() not in ("", "https", "http", "mailto"):
            return ""
        if parts.scheme.lower() in ("https", "http") and not parts.netloc:
            return ""
        if not parts.scheme and raw.startswith(("//", "\\")):
            return ""
        return raw
    except ValueError:
        return ""


def _render_gfm_cell(raw: str, parser: MarkdownStructureParser) -> str:
    """Render the same range-free Markdown inline semantics as the live table.

    Never execute raw HTML or accept an executable href from document text.
    """
    def render_one(item: dict) -> str:
        kind = item.get("type", "text")
        if kind in ("text", "code_inline"):
            content = _esc(item.get("text", ""))
            return f"<code>{content}</code>" if kind == "code_inline" else content
        content = "".join(render_one(child) for child in item.get("children", []))
        if kind == "strong": return f"<strong>{content}</strong>"
        if kind == "emphasis": return f"<em>{content}</em>"
        if kind == "strikethrough": return f"<del>{content}</del>"
        if kind in ("link", "autolink"):
            href = _safe_href(item.get("href"))
            return f'<a href="{_attr(href)}">{content}</a>' if href else content
        return content
    return "".join(render_one(item) for item in parser.inline_content(raw))


def render_html(blocks, *, title: str, theme: str = "light") -> str:
    """Render the block model as one printable HTML document."""

    palette = resolve_theme(theme)
    body = _render_blocks(list(blocks or []), palette)
    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        f"<style>\n{_stylesheet(palette)}\n</style>\n"
        "</head>\n<body>\n"
        '<main class="paper">\n'
        f"{body}\n"
        "</main>\n</body>\n</html>\n"
    )


def _stylesheet(palette: dict[str, str]) -> str:
    prose = font_stack(PROSE_FONTS)
    mono = font_stack(MONO_FONTS)
    tokens = "\n".join(
        f".tok-{kind} {{ color: {color}; }}"
        for kind, color in _token_map().items()
        if kind != "plain"
    )
    lines = [
        ":root {",
        f"  --doc-text: {palette['text']};",
        f"  --doc-heading: {palette['heading']};",
        f"  --doc-muted: {palette['muted']};",
        f"  --doc-link: {palette['link']};",
        f"  --doc-border: {palette['border']};",
        f"  --doc-paper: {palette['paper']};",
        f"  --doc-code-bg: {palette['code_bg']};",
        f"  --doc-code-text: {palette['code_text']};",
        f"  --doc-inline-code-bg: {palette['inline_code_bg']};",
        f"  --doc-inline-code-text: {palette['inline_code_text']};",
        f"  --doc-quote-text: {palette['quote_text']};",
        f"  --doc-quote-bar: {palette['quote_bar']};",
        f"  --doc-table-head-bg: {palette['table_head_bg']};",
        f"  --doc-zebra: {palette['zebra']};",
        f"  --doc-callout-bg: {palette['callout_bg']};",
        f"  --doc-callout-bar: {palette['callout_bar']};",
        f"  --doc-h1: {palette['h1']};",
        f"  --doc-h2: {palette['h2']};",
        f"  --doc-h3: {palette['h3']};",
        f"  --doc-h4: {palette['h4']};",
        f"  --doc-h5: {palette['h5']};",
        f"  --doc-h6: {palette['h6']};",
        "}",
        "@page {",
        "  size: A4;",
        "  margin: 18mm 16mm 20mm;",
        "  @bottom-center { content: counter(page); color: #747a83; font-size: 9pt; }",
        "}",
        f"html, body {{ margin: 0; padding: 0; background: var(--doc-paper); color: var(--doc-text); font-family: {prose}; font-size: 11pt; line-height: 1.7; }}",
        ".paper { box-sizing: border-box; max-width: 190mm; margin: 0 auto; padding: 6mm 0 14mm; }",
        ".block { page-break-inside: avoid; break-inside: avoid; }",
        "h1, h2, h3, h4, h5, h6 { color: var(--doc-heading); font-weight: 600; line-height: 1.35; margin: 1.4em 0 .6em; }",
        "h1 { font-size: 1.9em; color: var(--doc-h1); }",
        "h2 { font-size: 1.55em; color: var(--doc-h2); }",
        "h3 { font-size: 1.28em; color: var(--doc-h3); }",
        "h4 { font-size: 1.12em; color: var(--doc-h4); }",
        "h5 { font-size: 1.02em; color: var(--doc-h5); }",
        "h6 { font-size: .96em; color: var(--doc-h6); }",
        "p { margin: .7em 0; }",
        "p.paragraph { text-indent: 2em; line-height: 1.9; }",
        "blockquote p, li p, .callout p, figcaption { text-indent: 0; }",
        "a { color: var(--doc-link); text-decoration: underline; text-decoration-color: color-mix(in srgb, var(--doc-link) 34%, transparent); }",
        "strong { font-weight: 650; }",
        "em { font-style: italic; }",
        "del { text-decoration: line-through; color: var(--doc-muted); }",
        "code { font-family: " + mono + "; font-size: .92em; background: var(--doc-inline-code-bg); color: var(--doc-inline-code-text); padding: .1em .34em; border-radius: 3px; }",
        "pre.code { margin: .9em 0; padding: .8em 1em; background: var(--doc-code-bg); color: var(--doc-code-text); border: 1px solid var(--doc-border); border-radius: 5px; overflow-wrap: break-word; white-space: pre-wrap; }",
        "pre.code code { display: block; background: none; color: inherit; padding: 0; font-size: 9.5pt; line-height: 1.55; }",
        ".tok-plain { color: inherit; }",
        tokens,
        "blockquote { margin: .9em 0; padding: .1em 0 .1em .9em; border-left: 3px solid var(--doc-quote-bar); color: var(--doc-quote-text); }",
        ".callout { margin: .9em 0; padding: .7em .9em; background: var(--doc-callout-bg); border-left: 4px solid var(--doc-callout-bar); border-radius: 4px; }",
        ".callout-title { font-weight: 650; margin: 0 0 .25em; }",
        ".callout-body { margin: 0; white-space: pre-wrap; }",
        "ul.list, ol.list { margin: .6em 0; padding-left: 1.5em; }",
        "li { margin: .22em 0; }",
        ".task-checkbox { display: inline-block; width: 1.15em; }",
        "hr.thematic-break { border: none; border-top: 1px solid var(--doc-border); margin: 1.4em 0; }",
        "table.table { width: 100%; border-collapse: collapse; margin: 1em 0; font-size: .96em; }",
        "table.table th, table.table td { border: 1px solid var(--doc-border); padding: .45em .6em; vertical-align: top; }",
        "table.table th { background: var(--doc-table-head-bg); font-weight: 650; text-align: left; }",
        "table.table tbody tr:nth-child(even) { background: var(--doc-zebra); }",
        ".align-center { text-align: center; }",
        ".align-right { text-align: right; }",
        ".math { margin: .9em 0; font-family: " + mono + "; background: var(--doc-code-bg); border: 1px solid var(--doc-border); border-radius: 4px; padding: .6em .8em; white-space: pre-wrap; }",
        "figure.image { margin: 1em 0; text-align: center; }",
        "figure.image img { max-width: 100%; }",
        "figure.image figcaption { color: var(--doc-muted); font-size: .9em; margin-top: .35em; }",
        ".mindmap ul { list-style: none; padding-left: 1.2em; border-left: 1px solid var(--doc-border); }",
        ".mindmap > ul { border-left: none; padding-left: 0; }",
        ".mindmap li { margin: .18em 0; }",
        ".footnote, .link-definition { color: var(--doc-muted); font-size: .92em; margin: .4em 0; }",
        ".footnote-ref { font-size: .75em; vertical-align: super; color: var(--doc-link); }",
    ]
    return "\n".join(lines)


def _token_map() -> dict[str, str]:
    from .theme import HIGHLIGHT

    out = {kind: HIGHLIGHT.get(kind, "inherit") for kind in TOKEN_KINDS}
    out["plain"] = "inherit"
    return out


# ---------------------------------------------------------------------- blocks


def _render_blocks(blocks: list[Block], palette: dict[str, str]) -> str:
    parts: list[str] = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        if block.kind == "list-item":
            group: list[Block] = []
            while index < len(blocks) and blocks[index].kind == "list-item":
                group.append(blocks[index])
                index += 1
            parts.append(_render_list(group, palette))
            continue
        parts.append(_render_block(block, palette))
        index += 1
    return "\n".join(part for part in parts if part)


def _render_block(block: Block, palette: dict[str, str]) -> str:
    kind = block.kind
    if kind == "heading":
        level = max(1, min(6, block.level or 1))
        return f'<h{level} class="block heading">{_render_runs(block.runs, palette)}</h{level}>'
    if kind == "paragraph":
        return f'<p class="block paragraph">{_render_runs(block.runs, palette)}</p>'
    if kind == "blockquote":
        return f'<blockquote class="block blockquote">{_render_runs(block.runs, palette)}</blockquote>'
    if kind == "callout":
        title = f'<p class="callout-title">{_esc(block.title or block.variant)}</p>' if (block.title or block.variant) else ""
        body = _render_runs(block.runs, palette)
        return f'<div class="block callout callout-{_attr(str(block.variant).lower())}">{title}<p class="callout-body">{body}</p></div>'
    if kind == "thematic-break":
        return '<hr class="block thematic-break">'
    if kind in ("code-block", "mermaid"):
        language = block.language or ""
        return (
            f'<pre class="block code code-{_attr(language.lower() or "text")}" data-language="{_attr(language)}">'
            f"<code>{_render_code(block.code_lines)}</code></pre>"
        )
    if kind == "table":
        return _render_table(block, palette)
    if kind == "math":
        return f'<div class="block math">{_esc(block.tex or block.text)}</div>'
    if kind == "image":
        return _render_image(block)
    if kind == "mindmap":
        return f'<div class="block mindmap">{_render_tree(block.tree)}</div>'
    if kind == "footnote-definition":
        prefix = f"[^{_esc(block.label)}] " if block.label else ""
        return f'<div class="block footnote">{prefix}{_render_runs(block.runs, palette)}</div>'
    if kind == "link-definition":
        return f'<div class="block link-definition">[{_esc(block.label)}]: {_esc(block.href)}</div>'
    # Unknown block: degrade to its source text, never drop content.
    return f'<p class="block paragraph">{_esc(block.text or block.plain_text())}</p>'


def _render_list(blocks: list[Block], palette: dict[str, str]) -> str:
    """Render GFM list runs with independent automatic numbering."""
    if not blocks:
        return ""
    groups: list[list[Block]] = []
    for block in blocks:
        key = ("ol", block.marker[-1:]) if block.ordered else ("ul", block.marker)
        last = groups[-1][-1] if groups else None
        last_key = (("ol", last.marker[-1:]) if last.ordered else ("ul", last.marker)) if last else None
        if last_key != key:
            groups.append([])
        groups[-1].append(block)
    output = []
    for group in groups:
        tag = "ol" if group[0].ordered else "ul"
        attrs = ' class="list"'
        if tag == "ol":
            # The first Source marker sets the start, subsequent values do not.
            start_value = int(group[0].marker[:-1])
            if start_value != 1:
                attrs += f' start="{start_value}"'
        items = []
        for item in group:
            prefix = "" if item.checked is None else (
                f'<span class="task-checkbox">{"☑" if item.checked else "☐"}</span> '
            )
            inner = f"{prefix}{_render_runs(item.runs, palette)}"
            if item.children:
                inner += _render_list(list(item.children), palette)
            items.append(f"<li>{inner}</li>")
        output.append(f"<{tag}{attrs}>" + "".join(items) + f"</{tag}>")
    return "".join(output)


def _render_runs(runs, palette: dict[str, str]) -> str:
    parts: list[str] = []
    for run in runs or ():
        parts.append(_render_run(run, palette))
    return "".join(parts)


def _render_run(run: InlineRun, palette: dict[str, str]) -> str:
    if run.kind == "image":
        return _render_image(Block(kind="image", src=run.image_src, alt=run.image_alt))
    if run.kind == "math":
        return f'<span class="math-inline">{_esc(run.text)}</span>'
    if run.kind == "footnote":
        return f'<sup class="footnote-ref">{_esc(run.label or run.text)}</sup>'

    body = _esc(run.text)
    if run.code:
        body = f"<code>{body}</code>"
    if run.strike:
        body = f"<del>{body}</del>"
    if run.italic:
        body = f"<em>{body}</em>"
    if run.bold:
        body = f"<strong>{body}</strong>"
    if run.link_href:
        href = _safe_href(run.link_href)
        if href:
            body = f'<a href="{_attr(href)}">{body}</a>'
    return body


def _render_image(block: Block) -> str:
    if not block.src:
        return ""
    caption = f"<figcaption>{_esc(block.alt)}</figcaption>" if block.alt else ""
    return (
        '<figure class="block image">'
        f'<img src="{_attr(block.src)}" alt="{_attr(block.alt)}">'
        f"{caption}</figure>"
    )


def _render_table(block: Block, palette: dict[str, str]) -> str:
    alignments = list(block.alignments or [])

    def align_class(index: int) -> str:
        if index < len(alignments):
            value = str(alignments[index]).lower()
            if value in ("center", "right"):
                return f' class="align-{value}"'
        return ""

    parser = MarkdownStructureParser()
    head = "".join(f"<th{align_class(i)}>{_render_gfm_cell(cell, parser)}</th>" for i, cell in enumerate(block.headers))
    rows: list[str] = []
    for row in block.rows:
        cells = "".join(f"<td{align_class(i)}>{_render_gfm_cell(cell, parser)}</td>" for i, cell in enumerate(row))
        rows.append(f"<tr>{cells}</tr>")
    return (
        '<table class="block table">'
        f"<thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )


def _render_code(lines) -> str:
    if not lines:
        return ""
    out: list[str] = []
    for index, line in enumerate(lines):
        if index:
            out.append("\n")
        out.append(_render_code_line(line))
    return "".join(out)


def _render_code_line(line: tuple[Token, ...]) -> str:
    parts: list[str] = []
    for token in line:
        text = _esc(token.text)
        if token.kind in ("", "plain"):
            parts.append(text)
        else:
            parts.append(f'<span class="tok tok-{_attr(token.kind)}">{text}</span>')
    return "".join(parts)


def _render_tree(tree: dict | None) -> str:
    if not isinstance(tree, dict):
        return ""
    children = tree.get("children")
    if not children and tree.get("virtual"):
        return ""
    if tree.get("virtual"):
        return "<ul>" + "".join(_render_tree_node(child) for child in children or []) + "</ul>"
    return "<ul>" + _render_tree_node(tree) + "</ul>"


def _render_tree_node(node: dict) -> str:
    if not isinstance(node, dict):
        return ""
    label = _esc(node.get("label") or "")
    children = node.get("children") or []
    nested = ""
    if children:
        nested = "<ul>" + "".join(_render_tree_node(child) for child in children) + "</ul>"
    return f"<li>{label}{nested}</li>"


__all__ = ["render_html"]
