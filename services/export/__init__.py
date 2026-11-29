"""Export application services.

The package turns a Markdown source into *preview-format* documents — the same
content model the on-screen preview renders — for three output channels:

* ``html``  — one self-contained printable HTML page,
* ``docx``  — a real Word/WPS document via python-docx (optional dependency),
* ``pdf``   — the printable HTML converted by an injected browser printer port.

Nothing here imports ``weavien.core`` and ``weavien.interfaces`` together: the
export pipeline depends only on the contracts and the Markdown extension.
"""

from __future__ import annotations

from .blocks import Block, InlineRun, build_blocks
from .docx import render_docx
from .html import render_html
from .pdf import (
    convert_with_printer,
    html_fallback_path,
    printable_html,
    printer_available,
    write_printable_html,
)
from .theme import (
    COLOR,
    DEFAULT_THEME,
    HIGHLIGHT,
    LIGHT,
    palette,
    resolve_theme,
    theme_name,
    token_color,
)

__all__ = [
    "Block",
    "COLOR",
    "DEFAULT_THEME",
    "HIGHLIGHT",
    "InlineRun",
    "LIGHT",
    "build_blocks",
    "convert_with_printer",
    "html_fallback_path",
    "palette",
    "printable_html",
    "printer_available",
    "render_docx",
    "render_html",
    "resolve_theme",
    "theme_name",
    "token_color",
    "write_printable_html",
]
