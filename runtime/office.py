from __future__ import annotations

from pathlib import Path
from typing import Protocol

from services.export import (
    build_blocks,
    convert_with_printer,
    html_fallback_path,
    printable_html,
    printer_available,
    render_docx,
    render_html,
    write_printable_html,
)

from .files import FileSystemService
from services.export.image_embed import embed_local_images


class ExternalAppLauncher(Protocol):
    def open_path(self, path: str, app: str = "default") -> bool: ...


class NullExternalAppLauncher:
    def open_path(self, path: str, app: str = "default") -> bool:
        return False


class PdfPrinterPort(Protocol):
    """Host port that converts a printable HTML page into a PDF file."""

    def available(self) -> bool: ...

    def print_to_pdf(self, html_path: str, pdf_path: str) -> bool: ...


class NullPdfPrinter:
    """No-browser adapter: PDF export degrades to printable HTML."""

    def available(self) -> bool:
        return False

    def print_to_pdf(self, html_path: str, pdf_path: str) -> bool:
        return False


def _stem(value: str | None, fallback: str = "Document") -> str:
    try:
        name = Path(str(value or "")).stem
    except Exception:  # noqa: BLE001
        return fallback
    return name or fallback


class OfficeExportService:
    """Host-neutral document export service.

    导出内容生成属于 Python application service（preview 格式 + 语法高亮），
    选择保存位置、启动外部程序和生成 PDF 分别通过 FileSystemService /
    ExternalAppLauncher / PdfPrinterPort 端口完成。
    """

    def __init__(self, files: FileSystemService, launcher: ExternalAppLauncher | None = None) -> None:
        self._files = files
        self._launcher = launcher or NullExternalAppLauncher()
        self._printer: PdfPrinterPort | None = NullPdfPrinter()
        self._official_source_to_blocks = None

    def set_official_document_type(self, descriptor: dict) -> None:
        """Bind the registered document-type contribution to both output paths."""
        converter = descriptor.get('source_to_blocks') if isinstance(descriptor, dict) else None
        if not callable(converter):
            raise ValueError('invalid official document type contribution')
        self._official_source_to_blocks = converter

    def _official_blocks(self, text: str):
        if self._official_source_to_blocks is None:
            raise RuntimeError('公文文档类型插件未启用')
        return self._official_source_to_blocks(str(text or ''))

    def set_launcher(self, launcher: ExternalAppLauncher | None) -> None:
        self._launcher = launcher or NullExternalAppLauncher()

    def set_printer(self, printer: PdfPrinterPort | None) -> None:
        self._printer = printer or NullPdfPrinter()

    # ---------------------------------------------------------------- DOCX

    def export_docx(self, text: str, filename: str, style: str = "official",
                    open_with: str = "default", theme: str = "light", source_path: str | None = None) -> dict:
        """公文样式 (``style``) and colour theme (``theme``) are separate axes.

        The shell passes the author's colour theme; the layout style stays the
        product default unless a caller asks otherwise. Conflating the two made
        the 公文 layout unreachable from the UI.
        """
        try:
            import docx  # noqa: F401  (probe the optional dependency)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "success": False, "error": f"python-docx 不可用: {exc}"}

        # The saved Markdown path is authoritative for default output names.
        if source_path and Path(str(source_path)).suffix.lower() in (".md", ".markdown"):
            filename = Path(str(source_path)).stem + ".docx"
        target = self._files.choose_save_path(
            filename or "untitled.docx",
            ("Word Document (*.docx)", "All files (*.*)"),
        )
        if not target:
            return {"ok": False, "success": False, "cancelled": True, "error": None}
        if not str(target).lower().endswith(".docx"):
            target = f"{target}.docx"

        try:
            document = (self._official_blocks(text) if str(style or "").lower() == "official" else build_blocks(str(text or "")))
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            render_docx(document, target, theme=theme or "light", style=style or "official", source_path=source_path)
        except PermissionError:
            # Word/WPS holds an exclusive lock on the file it has open; a raw
            # errno string is not a usable message for the author.
            return {"ok": False, "success": False, "path": str(target),
                    "error": "文件正被 Word/WPS 占用，请关闭该文件后重试"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "success": False, "path": str(target), "error": str(exc)}

        opened = False
        if open_with:
            try:
                opened = bool(self._launcher.open_path(str(target), open_with))
            except Exception:  # noqa: BLE001
                opened = False
        return {"ok": True, "success": True, "path": str(target), "format": "docx", "opened": opened}

    def render_official_preview(self, text: str) -> dict:
        """Prefer PDF converted from the same official DOCX; fall back to portable PDF."""
        import base64
        try:
            blocks = self._official_blocks(text)
            from services.export.official_word_pdf import render_official_word_pdf
            data = render_official_word_pdf(blocks)
            engine = 'word' if data else 'portable'
            if data is None:
                from services.export.official_pdf import render_official_pdf
                data = render_official_pdf(blocks)
            if len(data) > 12 * 1024 * 1024:
                return {"ok": False, "error": "预览 PDF 过大，请缩小文档后重试。"}
            return {"ok": True, "pdfBase64": base64.b64encode(data).decode("ascii"), "engine": engine}
        except Exception as exc:
            return {"ok": False, "error": f"公文 PDF 预览生成失败：{exc}"}

    def render_print_html(self, text: str, title: str = "Document", theme: str = "light", source_path: str | None = None) -> dict:
        """Render a standalone, read-only print document without a save dialog."""
        try:
            document = build_blocks(str(text or ""))
            payload = render_html(document, title=str(title or "Document"), theme=theme)
            return {"ok": True, "html": embed_local_images(payload, source_path, allow_missing=True) if source_path else payload}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    # ---------------------------------------------------------------- HTML

    def export_html(self, text: str, filename: str = "untitled.html", theme: str = "light", source_path: str | None = None) -> dict:
        if source_path and Path(str(source_path)).suffix.lower() in (".md", ".markdown"):
            filename = Path(str(source_path)).stem + ".html"
        target = self._files.choose_save_path(
            filename or "untitled.html",
            ("HTML (*.html;*.htm)", "All files (*.*)"),
        )
        if not target:
            return {"ok": False, "success": False, "cancelled": True, "error": None}
        if not str(target).lower().endswith((".html", ".htm")):
            target = f"{target}.html"

        try:
            document = build_blocks(str(text or ""))
            payload = embed_local_images(render_html(document, title=_stem(filename), theme=theme), source_path, output_path=str(target))
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            Path(target).write_text(payload, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "success": False, "path": str(target), "error": str(exc)}
        return {"ok": True, "success": True, "path": str(target), "format": "html"}

    # ----------------------------------------------------------------- PDF

    def export_pdf(self, text: str, filename: str = "untitled.pdf", theme: str = "light", source_path: str | None = None) -> dict:
        if source_path and Path(str(source_path)).suffix.lower() in (".md", ".markdown"):
            filename = Path(str(source_path)).stem + ".pdf"
        target = self._files.choose_save_path(
            filename or "untitled.pdf",
            ("PDF (*.pdf)", "All files (*.*)"),
        )
        if not target:
            return {"ok": False, "success": False, "cancelled": True, "error": None}
        if not str(target).lower().endswith(".pdf"):
            target = f"{target}.pdf"

        try:
            payload = embed_local_images(printable_html(str(text or ""), title=_stem(filename), theme=theme), source_path, output_path=str(target))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "success": False, "path": str(target), "error": str(exc)}

        if printer_available(self._printer):
            try:
                if convert_with_printer(payload, target, self._printer):
                    return {"ok": True, "success": True, "path": str(target), "format": "pdf"}
            except Exception:  # noqa: BLE001 - fall through to printable HTML
                pass

        fallback = html_fallback_path(target)
        try:
            write_printable_html(payload, fallback)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "success": False, "path": fallback, "error": str(exc)}
        return {
            "ok": True,
            "success": True,
            "path": fallback,
            "format": "html",
            "note": "未找到可用于生成 PDF 的浏览器，已导出可打印 HTML",
        }
