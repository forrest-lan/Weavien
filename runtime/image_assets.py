"""Host filesystem capability for Markdown image assets.

No DocumentStore/CM dependencies. Asset files live beside a saved Markdown
file, under an ordinary relative ``assets/`` directory. Source changes are
never performed here; the caller must insert the returned Markdown reference.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
from pathlib import Path


class ImageAssetService:
    MAX_BYTES = 12 * 1024 * 1024
    FILE_TYPES = ("Images (*.png;*.jpg;*.jpeg;*.gif;*.webp)", "All files (*.*)")

    def __init__(self, files):
        self._files = files

    @staticmethod
    def _kind(data: bytes) -> str:
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"
        if data.startswith(b"\xff\xd8\xff"):
            return "jpg"
        if data.startswith((b"GIF87a", b"GIF89a")):
            return "gif"
        if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
            return "webp"
        raise ValueError("不支持的图片类型，请选择 PNG、JPEG、GIF 或 WebP")

    @staticmethod
    def _document_path(document_path: str) -> Path:
        if not isinstance(document_path, str) or not document_path.strip():
            raise ValueError("请先保存 Markdown 文档再插入图片")
        path = Path(document_path).expanduser().resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in {".md", ".markdown", ".txt"}:
            raise ValueError("图片只能导入已保存的 Markdown 文档")
        return path

    def import_file(self, document_path: str) -> dict:
        document = self._document_path(document_path)
        selected = self._files.choose_open_path(self.FILE_TYPES, str(document.parent))
        if not selected:
            return {"ok": True, "cancelled": True}
        source = Path(selected)
        if not source.is_file() or source.stat().st_size > self.MAX_BYTES:
            raise ValueError("图片文件不存在或超过 12 MB")
        with source.open("rb") as stream:
            data = stream.read(self.MAX_BYTES + 1)
        return self._save(document, data, source.stem)

    def import_base64(self, document_path: str, base64_data: str, name: str = "图片") -> dict:
        document = self._document_path(document_path)
        if not isinstance(base64_data, str) or len(base64_data) > (self.MAX_BYTES * 4 // 3 + 16):
            raise ValueError("图片数据超过 12 MB")
        # Accept only base64, not an arbitrary data URI or executable content.
        try:
            data = base64.b64decode(base64_data, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("图片编码无效") from exc
        return self._save(document, data, name)

    def _save(self, document: Path, data: bytes, name: str) -> dict:
        if not data or len(data) > self.MAX_BYTES:
            raise ValueError("图片为空或超过 12 MB")
        ext = self._kind(data)
        root = document.parent
        folder = root / "assets"
        if folder.is_symlink():
            raise ValueError("素材目录不允许是符号链接")
        folder.mkdir(exist_ok=True)
        if not folder.is_dir() or folder.resolve() != (root / "assets").resolve():
            raise ValueError("素材目录不可用")
        digest = hashlib.sha256(data).hexdigest()
        # Content-addressing makes repeated paste/import idempotent and avoids
        # collisions between different source image filenames.
        filename = f"image-{digest[:24]}.{ext}"
        target = folder / filename
        reused = target.exists()
        if reused:
            if not target.is_file() or target.is_symlink() or target.read_bytes() != data:
                raise ValueError("已有同名素材文件与图片内容冲突")
        else:
            try:
                with target.open("xb") as out:
                    out.write(data)
            except FileExistsError:
                if target.read_bytes() != data:
                    raise ValueError("素材文件冲突") from None
            except Exception:
                target.unlink(missing_ok=True)
                raise
        # ASCII-only filename yields portable unescaped Markdown destinations.
        return {"ok": True, "reference": f"assets/{filename}", "name": str(name or "图片")[:100],
                "size": len(data), "reused": reused}
