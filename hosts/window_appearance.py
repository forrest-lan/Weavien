"""Shared visual resources and read-only appearance for secondary WebViews."""
from pathlib import Path
import sys


def appearance_snapshot(bridge):
    getter = getattr(bridge, 'settings_get', None)
    result = getter('appearance') if callable(getter) else {}
    return result if isinstance(result, dict) else {}


def embed_appearance(html):
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    css = (root / 'css/theme_visuals.css').read_text(encoding='utf-8')
    script = (root / 'js/shell/standalone_appearance.js').read_text(encoding='utf-8')
    return html.replace('</head>', '<style>' + css + '</style></head>').replace('</body>', '<script>' + script + '</script></body>')
