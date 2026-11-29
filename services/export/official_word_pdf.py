"""Optional fidelity-first PDF conversion of the *actual* official DOCX.

Uses installed Microsoft Word on Windows when available. Never installs software,
changes document defaults, or saves anything outside a temporary directory.
The portable ReportLab preview remains a fallback for machines without Word.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .docx import render_docx


def render_official_word_pdf(blocks) -> bytes | None:
    """Return Word-rendered PDF bytes, or None when Word cannot be used."""
    if sys.platform != 'win32':
        return None
    with TemporaryDirectory(prefix='weavien-official-') as folder:
        docx_path = Path(folder) / 'official.docx'
        pdf_path = Path(folder) / 'official.pdf'
        render_docx(blocks, docx_path, style='official')
        # No user text enters the PowerShell code: arguments are passed via the
        # generated, ASCII-only temporary directory path encoded as base64.
        script = r'''
$ErrorActionPreference = 'Stop'
$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($env:WEAVIEN_PREVIEW_DOCX, $false, $true)
    $document.ExportAsFixedFormat($env:WEAVIEN_PREVIEW_PDF, 17)
} finally {
    if ($null -ne $document) { $document.Close($false) | Out-Null }
    if ($null -ne $word) { $word.Quit() | Out-Null }
}
'''
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        env = os.environ.copy()
        env['WEAVIEN_PREVIEW_DOCX'] = str(docx_path)
        env['WEAVIEN_PREVIEW_PDF'] = str(pdf_path)
        try:
            result = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                env=env, capture_output=True, timeout=45, check=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0 or not pdf_path.is_file():
            return None
        data = pdf_path.read_bytes()
        return data if data.startswith(b'%PDF-') else None
