"""Export palettes for the printable document channels.

The export renderers are host-neutral and cannot read the browser's computed
CSS, so the product document theme is mirrored here as one explicit, auditable
table of colours.  Two palettes exist:

``light``
    The default reading theme of the editor document surface.
``color`` (色彩化)
    The same document with per-level heading accents and tinted code/quote
    surfaces.

Both palettes deliberately share the syntax-highlighting vocabulary: a token's
colour is a property of the token kind, not of the document theme, so code reads
identically in a Word file, a printed PDF and on screen.
"""

from __future__ import annotations

# Document-role colours for the default theme.
LIGHT: dict[str, str] = {
    "text": "#33353a",
    "heading": "#24262b",
    "muted": "#747a83",
    "link": "#2f6bb0",
    "code_bg": "#f6f7f8",
    "code_text": "#3a3d43",
    "border": "#e5e7ea",
    "quote_text": "#33353a",
    "quote_bar": "#d3d7dc",
    "table_head_bg": "#f7f8f9",
    "zebra": "#fcfcfd",
    "paper": "#ffffff",
    "inline_code_bg": "#f6f7f8",
    "inline_code_text": "#3a3d43",
    "h1": "#24262b",
    "h2": "#24262b",
    "h3": "#24262b",
    "h4": "#24262b",
    "h5": "#24262b",
    "h6": "#24262b",
    "callout_bg": "#f7f8f9",
    "callout_bar": "#d3d7dc",
}

# 色彩化 palette: per-level heading accents and tinted surfaces.
COLOR: dict[str, str] = {
    "text": "#31343a",
    "heading": "#1f2a37",
    "muted": "#747a83",
    "link": "#2f6bb0",
    "code_bg": "#f7f9fc",
    "code_text": "#33415c",
    "border": "#e5e7ea",
    "quote_text": "#4a5560",
    "quote_bar": "#9fb4d4",
    "table_head_bg": "#f2f6fc",
    "zebra": "#fbfcfe",
    "paper": "#ffffff",
    "inline_code_bg": "#f2f5fb",
    "inline_code_text": "#3a4a6b",
    "h1": "#2f6bb0",
    "h2": "#2f7d6b",
    "h3": "#a35b2a",
    "h4": "#6b5aa6",
    "h5": "#6b5aa6",
    "h6": "#6b5aa6",
    "callout_bg": "#f2f6fc",
    "callout_bar": "#9fb4d4",
}

# One highlight vocabulary for both HTML and DOCX.  ``plain`` is intentionally
# absent: plain code inherits the palette's ``code_text`` so a diff/plain block
# still matches the surrounding document theme.
HIGHLIGHT: dict[str, str] = {
    "comment": "#7c8698",
    "string": "#2f7d4f",
    "number": "#b1560f",
    "keyword": "#8b3fa8",
    "literal": "#b1560f",
    "type": "#2f6bb0",
    "function": "#1f6fbf",
    "operator": "#6b7280",
    "punctuation": "#6b7280",
    "tag": "#b03a3a",
    "attribute": "#2f7d6b",
    "property": "#2f6bb0",
    "selector": "#7a5af8",
    "meta": "#7c8698",
    "inserted": "#2f7d4f",
    "deleted": "#b03a3a",
}

_THEMES: dict[str, dict[str, str]] = {"light": LIGHT, "color": COLOR}

DEFAULT_THEME = "light"

#: Fonts used by the printable HTML channel.  They are local families only:
#: an export must never depend on a remote font URL.
PROSE_FONTS = (
    "Inter",
    "Segoe UI",
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "PingFang SC",
    "Hiragino Sans GB",
    "system-ui",
    "-apple-system",
    "sans-serif",
)
MONO_FONTS = (
    "ui-monospace",
    "SFMono-Regular",
    "Cascadia Mono",
    "Consolas",
    "Liberation Mono",
    "Menlo",
    "monospace",
)

WORD_PROSE_FONT = "Microsoft YaHei UI"
WORD_MONO_FONT = "Consolas"


def resolve_theme(name: str | None) -> dict[str, str]:
    """Return a palette for ``name``, falling back to the default theme."""

    key = str(name or "").strip().lower()
    return _THEMES.get(key, LIGHT)


def theme_name(name: str | None) -> str:
    key = str(name or "").strip().lower()
    return key if key in _THEMES else DEFAULT_THEME


def palette(name: str | None = None) -> dict[str, str]:
    """Public alias used by the runtime glue."""

    return dict(resolve_theme(name))


def token_color(kind: str, name: str | None = None, *, fallback: str | None = None) -> str:
    """Colour for one highlight token kind in a theme (never raises)."""

    theme = resolve_theme(name)
    known = HIGHLIGHT.get(str(kind or ""))
    if known:
        return known
    if fallback:
        return fallback
    return theme["code_text"]


def font_stack(families: tuple[str, ...]) -> str:
    """CSS font-family value for local families only (quoted when needed)."""

    out: list[str] = []
    for family in families:
        if family.startswith("-") or family in ("system-ui", "sans-serif", "monospace", "ui-monospace"):
            out.append(family)
        else:
            out.append(f'"{family}"')
    return ", ".join(out)
