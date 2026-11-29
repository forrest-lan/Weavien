"""Owned assets of the built-in official-document plugin.

The export services intentionally consume these through narrow accessors; they
remain generic document renderers and do not maintain their own official copies.
"""
from __future__ import annotations

import json
from pathlib import Path

_RESOURCE_DIR = Path(__file__).resolve().parent


def official_layout() -> dict:
    return json.loads((_RESOURCE_DIR / "layout.json").read_text(encoding="utf-8"))


def official_template_path() -> Path:
    return _RESOURCE_DIR / "official_standard.docx"


def official_preview_css_path() -> str:
    """Public static URL; actual stylesheet remains in web assets."""
    return "./css/official_preview_page.css"
