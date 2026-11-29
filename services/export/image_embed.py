"""Embed local Markdown images in standalone HTML and PDF print HTML."""
from __future__ import annotations

import base64
import html
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

# The HTML renderer emits double-quoted src, but support single quotes and
# unquoted attributes from other producers too. Never match escaped text.
_IMG = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*)(["\'])(.*?)\2', re.IGNORECASE | re.DOTALL)
_MIMES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
          '.gif': 'image/gif', '.webp': 'image/webp', '.svg': 'image/svg+xml',
          '.bmp': 'image/bmp', '.avif': 'image/avif'}
_MAX_IMAGE = 24 * 1024 * 1024


def _public_resource(raw: str) -> Path | None:
    """Map browser /public/* URLs to the desktop's bundled static resources.

    Never treat a browser-rooted path as a Windows drive-rooted path.
    The same package root works in sources and PyInstaller onefile/onedir.
    """
    normalized = unquote(raw).replace('\\', '/')
    if not normalized.startswith('/public/'):
        return None
    relative = normalized.removeprefix('/public/')
    roots = [Path(getattr(sys, '_MEIPASS'))] if getattr(sys, 'frozen', False) else []
    roots.append(Path(__file__).resolve().parents[2])
    for root in roots:
        public = (root / 'public').resolve()
        result = (public / relative).resolve()
        if result.is_relative_to(public) and result.is_file():
            return result
    # If the URL points outside the resource tree, never fall back to C:/public.
    raise FileNotFoundError(f'程序内置图片不存在：{raw}（public 资源目录）')


def embed_local_images(page: str, source_path: str | None, *, output_path: str | None = None, allow_missing: bool = False) -> str:
    """Embed every local img src; never report success while local refs remain.

    Relative assets must resolve against the source Markdown, not the export
    destination or application's working directory. For an unsaved document,
    only output-directory images can be unambiguously resolved.
    """
    root = Path(source_path).expanduser().resolve().parent if source_path else (
        Path(output_path).expanduser().resolve().parent if output_path else None)

    def replace(match: re.Match) -> str:
        original = html.unescape(match.group(3)).strip()
        if not original:
            raise ValueError('图片地址为空，无法导出')
        if original.startswith('//'):
            return match.group(0)
        # Windows absolute paths have a drive letter, not a URI scheme.
        windows_absolute = bool(re.match(r'^[A-Za-z]:[\\/]', original))
        parts = urlsplit(original) if not windows_absolute else None
        if parts and parts.scheme.lower() in ('data', 'http', 'https'):
            return match.group(0)
        if parts and parts.scheme.lower() not in ('', 'file'):
            raise ValueError(f'不支持的本地图片地址：{original}')
        if parts and parts.scheme.lower() == 'file':
            # file:///C:/x.png on Windows, file:///tmp/x.png on POSIX
            raw = url2pathname(unquote(parts.path))
            if parts.netloc:
                raw = f'//{parts.netloc}{raw}'
            if re.match(r'^/[A-Za-z]:/', raw):
                raw = raw[1:]
        else:
            raw = unquote(parts.path if parts else original).replace('\\', '/')
        public_candidate = _public_resource(raw)
        candidate = public_candidate if public_candidate is not None else Path(raw).expanduser()
        if public_candidate is None and not candidate.is_absolute() and not windows_absolute:
            if root is None:
                raise ValueError(f'图片是相对路径但文档尚未保存，无法定位：{original}。请先保存 Markdown 文件。')
            candidate = root / candidate
        ext = candidate.suffix.lower()
        if ext not in _MIMES:
            raise ValueError(f'图片格式不支持嵌入：{original}')
        if not candidate.is_file():
            raise FileNotFoundError(f'图片不存在：{original}（查找位置：{candidate}）')
        if candidate.stat().st_size > _MAX_IMAGE:
            raise ValueError(f'图片超过 24 MB：{original}')
        encoded = base64.b64encode(candidate.read_bytes()).decode('ascii')
        uri = f'data:{_MIMES[ext]};base64,{encoded}'
        return f'{match.group(1)}{match.group(2)}{uri}{match.group(2)}'

    def replace_or_keep(match: re.Match) -> str:
        try:
            return replace(match)
        except (OSError, ValueError):
            if not allow_missing:
                raise
            return match.group(0)

    return _IMG.sub(replace_or_keep, page)


def image_bytes_for_word(src: str, source_path: str | None) -> tuple[bytes, str]:
    """Resolve Word images exactly as the HTML export does (including /public)."""
    raw = html.unescape(str(src or "").strip())
    if not raw:
        raise ValueError("Word 图片地址为空")
    if raw.lower().startswith('data:image/'):
        header, sep, payload = raw.partition(',')
        if not sep or ';base64' not in header.lower():
            raise ValueError(f"Word 不支持该图片 Data URI：{header[:80]}")
        subtype = header.split('/')[1].split(';')[0].lower()
        suffix = '.jpg' if subtype in ('jpeg', 'jpg') else '.' + subtype
        if suffix not in _MIMES:
            raise ValueError(f"Word 不支持该图片格式：{subtype}")
        data = base64.b64decode(payload, validate=True)
        if len(data) > _MAX_IMAGE:
            raise ValueError("图片超过 24 MB")
        return data, suffix
    if raw.startswith('//') or raw.lower().startswith(('http://', 'https://', 'blob:')):
        raise ValueError(f"Word 导出尚不能离线嵌入网络或 Blob 图片：{raw}")
    windows_absolute = bool(re.match(r'^[A-Za-z]:[\\/]', raw))
    parts = urlsplit(raw) if not windows_absolute else None
    if parts and parts.scheme == 'file':
        location = url2pathname(unquote(parts.path))
        if parts.netloc:
            location = f'//{parts.netloc}{location}'
        if re.match(r'^/[A-Za-z]:/', location):
            location = location[1:]
    elif parts and parts.scheme:
        raise ValueError(f"Word 图片地址不支持：{raw}")
    else:
        location = unquote(parts.path if parts else raw).replace('\\', '/')
    public = _public_resource(location)
    path = public if public is not None else Path(location).expanduser()
    if public is None and not path.is_absolute() and not windows_absolute:
        if not source_path:
            raise ValueError(f"请先保存 Markdown 后导出相对路径图片：{raw}")
        path = Path(source_path).expanduser().resolve().parent / path
    if not path.is_file():
        raise FileNotFoundError(f"Word 图片不存在：{raw}（查找位置：{path}）")
    if path.suffix.lower() not in _MIMES:
        raise ValueError(f"Word 图片格式不支持：{raw}")
    if path.stat().st_size > _MAX_IMAGE:
        raise ValueError(f"图片超过 24 MB：{raw}")
    return path.read_bytes(), path.suffix.lower()


def svg_png_for_word(svg: bytes, src: str, source_path: str | None = None) -> bytes:
    """Use a packaged raster sibling first; convert other SVGs with bundled CairoSVG.

    The built-in welcome/demo SVG must work in portable builds even when the
    optional SVG conversion stack was not included in older environments.
    """
    import importlib

    public_svg = _public_resource(src) if str(src).startswith('/public/') else None
    if public_svg is not None:
        png = public_svg.with_suffix('.png')
        if png.is_file():
            return png.read_bytes()
    try:
        converter = importlib.import_module('cairosvg')
    except ImportError as exc:
        raise RuntimeError(
            'Word SVG 转换组件未包含在当前运行环境中；请使用包含 CairoSVG 的新版程序，'
            '或将该 SVG 另存为 PNG 后导出。'
        ) from exc
    try:
        return converter.svg2png(bytestring=svg)
    except Exception as exc:
        raise ValueError(f'Word SVG 转 PNG 失败：{src}（{exc}）') from exc
