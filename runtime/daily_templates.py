from __future__ import annotations

import re
from pathlib import Path


class DailyTemplateService:
    """Read built-in Daily templates from shipped Markdown files and keep
    user templates as separate Markdown files in the writable user-data area.

    The service deliberately does not use the active Workspace: templates are
    application resources, not documents in the user's current project.
    """

    BUILTIN = {
        "daily.default": ("default.md", "默认每日模板"),
        "daily.research": ("research.md", "研究工作模板"),
        "daily.writing": ("writing.md", "写作工作模板"),
    }

    def __init__(self, resource_root: Path | str, user_root: Path | str):
        self.resource_root = (Path(resource_root).resolve() / "templates" / "daily")
        self.user_root = (Path(user_root).resolve() / "templates" / "daily" / "custom")

    @staticmethod
    def _safe_id(value: str) -> str:
        value = str(value or "").strip()
        if not re.fullmatch(r"custom\.[a-zA-Z0-9_-]{1,64}", value):
            raise ValueError("无效的自定义模板标识")
        return value

    @staticmethod
    def _display_name(path: Path) -> str:
        try:
            first = path.read_text(encoding="utf-8").splitlines()[0].strip()
            if first.startswith("# ") and first[2:].strip():
                return first[2:].strip()[:40]
        except (OSError, IndexError):
            pass
        text = path.stem.replace("_", " ").replace("-", " ").strip()
        return text or "未命名模板"

    def list(self) -> dict:
        items = []
        for template_id, (filename, name) in self.BUILTIN.items():
            path = self.resource_root / filename
            if path.is_file():
                items.append({"id": template_id, "name": self._display_name(path) or name, "builtin": True})
        if self.user_root.is_dir():
            for path in sorted(self.user_root.glob("*.md"), key=lambda item: item.name.casefold()):
                if not path.is_file():
                    continue
                template_id = f"custom.{path.stem}"
                if re.fullmatch(r"custom\.[a-zA-Z0-9_-]{1,64}", template_id):
                    items.append({"id": template_id, "name": self._display_name(path), "builtin": False})
        return {"ok": True, "templates": items}

    def read(self, template_id: str) -> dict:
        try:
            template_id = str(template_id or "")
            if template_id in self.BUILTIN:
                filename, name = self.BUILTIN[template_id]
                path = self.resource_root / filename
                builtin = True
            else:
                template_id = self._safe_id(template_id)
                path = self.user_root / f"{template_id.split('.', 1)[1]}.md"
                name = self._display_name(path)
                builtin = False
            resolved = path.resolve(strict=True)
            allowed_root = self.resource_root.resolve() if builtin else self.user_root.resolve()
            if allowed_root not in resolved.parents or not resolved.is_file() or resolved.suffix.lower() != ".md":
                raise ValueError("模板路径无效")
            content = resolved.read_text(encoding="utf-8")
            if len(content) > 12000:
                raise ValueError("模板内容超过 12000 字符限制")
            return {"ok": True, "id": template_id, "name": name, "builtin": builtin, "content": content, "path": str(resolved)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def save(self, template_id: str | None, name: str, content: str) -> dict:
        try:
            name = str(name or "").strip()
            content = str(content or "")
            if not name or len(name) > 40:
                raise ValueError("模板名称不能为空，且不超过 40 个字符")
            if not content.strip() or len(content) > 12000:
                raise ValueError("模板内容不能为空，且不超过 12000 字符")
            if template_id:
                template_id = self._safe_id(template_id)
                stem = template_id.split(".", 1)[1]
            else:
                import uuid
                stem = uuid.uuid4().hex[:12]
                template_id = f"custom.{stem}"
            self.user_root.mkdir(parents=True, exist_ok=True)
            path = (self.user_root / f"{stem}.md").resolve()
            if self.user_root.resolve() not in path.parents:
                raise ValueError("模板路径无效")
            # The display name is represented by a Markdown H1; the file itself
            # remains an ordinary editable Markdown document.
            lines = content.splitlines()
            if lines and lines[0].lstrip().startswith("# "):
                lines[0] = f"# {name}"
                content = "\n".join(lines)
            else:
                content = f"# {name}\n\n{content.lstrip()}"
            path.write_text(content, encoding="utf-8")
            return {"ok": True, "id": template_id, "name": name, "builtin": False, "path": str(path)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def delete(self, template_id: str) -> dict:
        try:
            template_id = self._safe_id(template_id)
            path = (self.user_root / f"{template_id.split('.', 1)[1]}.md").resolve(strict=True)
            if self.user_root.resolve() not in path.parents or not path.is_file():
                raise ValueError("模板文件不存在")
            path.unlink()
            return {"ok": True, "id": template_id}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def write_daily_plan(self, day_key: str, content: str, overwrite: bool = False) -> dict:
        """Persist a day's working plan as an ordinary Markdown document."""
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day_key or "")):
                raise ValueError("无效的日期")
            content = str(content or "")
            if len(content) > 30000:
                raise ValueError("每日安排超过 30000 字符限制")
            root = self.user_root.parent / "records"
            root.mkdir(parents=True, exist_ok=True)
            path = (root / f"{day_key}.md").resolve()
            if root.resolve() not in path.parents:
                raise ValueError("每日安排路径无效")
            if overwrite or not path.exists():
                path.write_text(content or f"# {day_key} 每日安排\n", encoding="utf-8")
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

