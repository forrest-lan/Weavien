"""Microsoft MarkItDown based document import."""
from __future__ import annotations

from pathlib import Path
from typing import Any

_CONVERTED = {".docx", ".docm", ".pdf"}
_TEXT = {".txt", ".md", ".markdown"}
_SUPPORTED = _CONVERTED | _TEXT


class MarkItDownImportService:
    """Convert Word/WPS DOCX documents through Microsoft MarkItDown."""

    def parse(self, path: str | Path) -> dict[str, Any]:
        resolved = Path(path).expanduser().resolve(strict=True)
        if not resolved.is_file():
            raise ValueError("导入文件不存在")
        if resolved.suffix.lower() not in _SUPPORTED:
            raise ValueError("当前支持 .docx/.docm/.pdf/.txt/.md/.markdown；旧 .doc/.wps 请先另存为 DOCX")
        if resolved.suffix.lower() in _TEXT:
            markdown, encoding = self._read_text(resolved)
            if not markdown.strip():
                raise ValueError("文档中没有可导入的文本内容")
            return {
                "ok": True, "path": str(resolved), "title": resolved.stem[:200],
                "suggestedName": f"{resolved.stem[:200]}.md", "markdown": markdown,
                "warnings": [] if encoding == "utf-8-sig" else [f"源文件使用 {encoding} 解码"],
                "parserVersion": f"text:{encoding}",
            }
        try:
            from markitdown import MarkItDown
        except ImportError as exc:
            raise ValueError("缺少微软 MarkItDown 转换库，请在当前 Python 环境运行：python -m pip install markitdown[docx,pdf]") from exc
        try:
            result = MarkItDown().convert(str(resolved))
        except Exception as exc:
            raise ValueError(f"文档转换失败：{exc}") from exc
        markdown = str(getattr(result, "text_content", "") or "").strip()
        if not markdown:
            raise ValueError("文档中没有可导入的文本内容")
        title = str(getattr(result, "title", "") or "").strip() or resolved.stem
        return {
            "ok": True,
            "path": str(resolved),
            "title": title[:200],
            "suggestedName": f"{title[:200]}.md",
            "markdown": markdown,
            "warnings": [],
            "parserVersion": "markitdown:0.1",
        }

    def parse_many(self, paths) -> dict[str, Any]:
        if isinstance(paths, (str, bytes, Path)) or not isinstance(paths, (list, tuple)):
            raise TypeError("批量导入路径必须是数组")
        if not paths or len(paths) > 100:
            raise ValueError("批量导入文件数必须在 1 到 100 之间")
        items, errors = [], []
        for path in paths:
            try:
                items.append(self.parse(path))
            except Exception as exc:
                errors.append({"path": str(path), "error": str(exc)})
        return {"ok": not errors, "items": items, "errors": errors,
                "processed": len(items), "failed": len(errors)}

    @staticmethod
    def _read_text(path: Path) -> tuple[str, str]:
        failures = []
        for encoding in ("utf-8-sig", "utf-16", "gb18030"):
            try:
                return path.read_text(encoding=encoding), encoding
            except UnicodeError as exc:
                failures.append(exc)
        raise ValueError("文本编码无法识别") from failures[-1]
