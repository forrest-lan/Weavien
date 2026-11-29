"""Headless browser PDF printer host adapter.

Weavien ships no Python PDF library.  The kernel renders one self-contained
printable HTML page (``services.export.pdf.printable_html``) and this adapter —
the only place that knows about a concrete browser — converts it with
Chromium's headless ``--print-to-pdf``.

The adapter is deliberately total: a missing browser, a crash, a timeout or a
leftover empty file all resolve to ``False``/``None`` rather than an exception,
because PDF export must degrade to printable HTML instead of failing an export.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

#: Well-known install locations, most specific first.  ``shutil.which`` is
#: consulted afterwards so a PATH-installed Chromium is still discovered.
_CANDIDATE_PATHS = (
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Chromium\Application\chrome.exe",
    "/usr/bin/microsoft-edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
_CANDIDATE_NAMES = ("msedge", "msedge.exe", "chrome", "chrome.exe", "chromium", "chromium-browser")


class BrowserPdfPrinter:
    """Convert printable HTML to PDF with a Chromium-based browser."""

    def __init__(self, candidates: tuple[str, ...] | None = None, timeout: float = 120.0) -> None:
        self._candidates = tuple(candidates) if candidates else _CANDIDATE_PATHS
        self._timeout = float(timeout)

    # ------------------------------------------------------------------ probe

    def find_browser(self) -> str | None:
        for candidate in self._candidates:
            try:
                if candidate and Path(candidate).is_file():
                    return str(candidate)
            except OSError:
                continue
        for name in _CANDIDATE_NAMES:
            try:
                found = shutil.which(name)
            except Exception:  # noqa: BLE001
                found = None
            if found:
                return str(found)
        return None

    def available(self) -> bool:
        try:
            return self.find_browser() is not None
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ print

    def print_to_pdf(self, html_path: str, pdf_path: str) -> bool:
        """Print ``html_path`` to ``pdf_path``; return whether a PDF was written."""

        try:
            return self._print(html_path, pdf_path)
        except Exception:  # noqa: BLE001 - never raise out of a host port
            return False

    def _print(self, html_path: str, pdf_path: str) -> bool:
        browser = self.find_browser()
        if not browser:
            return False
        source = Path(html_path)
        # Chromium resolves a relative --print-to-pdf value against its own
        # working directory, so the target must always be absolute.
        target = Path(pdf_path).absolute()
        if not source.is_file():
            return False

        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            if target.exists():
                target.unlink()
        except OSError:
            pass

        with tempfile.TemporaryDirectory(prefix="weavien-print-") as profile:
            uri = source.resolve().as_uri()
            command = [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile}",
                f"--print-to-pdf={str(target)}",
                uri,
            ]
            creationflags = 0
            if sys.platform.startswith("win"):
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                subprocess.run(
                    command,
                    timeout=self._timeout,
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                )
            except subprocess.TimeoutExpired:
                return _written(target)
            except Exception:  # noqa: BLE001
                return _written(target)

        return _written(target)


def _written(target: Path) -> bool:
    try:
        return target.is_file() and target.stat().st_size > 0
    except OSError:
        return False


__all__ = ["BrowserPdfPrinter"]
