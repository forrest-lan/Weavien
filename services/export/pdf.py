"""PDF channel: printable HTML plus the glue that drives a printer port.

There is deliberately no Python PDF library dependency.  Weavien already renders
the document once as a self-contained printable HTML page (the same page the
HTML export writes); a Chromium-based browser in ``hosts/`` converts that page
with headless ``--print-to-pdf``.  When no browser is available the runtime
degrades to the printable HTML instead of failing.
"""

from __future__ import annotations

from pathlib import Path
import tempfile

from .blocks import build_blocks
from .html import render_html


def printable_html(
    text: str,
    *,
    title: str = "Document",
    theme: str = "light",
    path: str | None = None,
    document_id: str = "export",
    revision: int = 1,
) -> str:
    """Render Markdown source straight to the printable HTML page."""

    blocks = build_blocks(str(text if text is not None else ""), document_id=document_id, revision=revision, path=path)
    return render_html(blocks, title=title, theme=theme)


def write_printable_html(html_text: str, target_path: str | Path) -> str:
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(str(html_text), encoding="utf-8")
    return str(target)


def printer_available(printer) -> bool:
    """True when the injected printer port claims it can print right now."""

    if printer is None:
        return False
    probe = getattr(printer, "available", None)
    if callable(probe):
        try:
            return bool(probe())
        except Exception:  # noqa: BLE001
            return False
    return True


def convert_with_printer(html_text: str, target_pdf: str | Path, printer) -> bool:
    """Write a temporary page and let the printer port convert it.

    Returns True only when the printer reported success *and* left a non-empty
    PDF behind, so a no-op port can never masquerade as a working one.
    """

    pdf = Path(target_pdf)
    pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="weavien-pdf-") as folder:
        page = Path(folder) / "document.html"
        page.write_text(str(html_text), encoding="utf-8")
        reported = bool(printer.print_to_pdf(str(page), str(pdf)))
    try:
        written = pdf.is_file() and pdf.stat().st_size > 0
    except OSError:
        written = False
    return reported and written


def html_fallback_path(target_pdf: str | Path) -> str:
    return str(Path(target_pdf).with_suffix(".html"))


__all__ = [
    "convert_with_printer",
    "html_fallback_path",
    "printable_html",
    "printer_available",
    "write_printable_html",
]
