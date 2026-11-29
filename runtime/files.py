from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class FileDialogPort(Protocol):
    """Host-neutral file-dialog port used by the Python runtime."""

    def choose_open_file(
        self,
        file_types: tuple[str, ...],
        initial_directory: str | None = None,
    ) -> str | None: ...

    def choose_save_file(
        self,
        default_name: str,
        file_types: tuple[str, ...],
        initial_directory: str | None = None,
    ) -> str | None: ...

    def choose_directory(self, initial_directory: str | None = None) -> str | None: ...


class NullFileDialog:
    """No-GUI dialog adapter for tests/browser-only runtime."""

    def choose_open_file(self, file_types: tuple[str, ...], initial_directory: str | None = None) -> str | None:
        return None

    def choose_save_file(self, default_name: str, file_types: tuple[str, ...], initial_directory: str | None = None) -> str | None:
        return None

    def choose_directory(self, initial_directory: str | None = None) -> str | None:
        return None


class FileSystemService:
    """Local Python filesystem capability.

    Reading/writing belongs here; path selection is delegated through the
    replaceable FileDialogPort.  This service owns no document semantics.
    """

    FILE_TYPES = (
        "Markdown (*.md;*.markdown;*.txt)",
        "All files (*.*)",
    )

    def __init__(self, dialog: FileDialogPort | None = None) -> None:
        self._dialog: FileDialogPort = dialog or NullFileDialog()

    def set_dialog(self, dialog: FileDialogPort | None) -> None:
        self._dialog = dialog or NullFileDialog()

    @staticmethod
    def _absolute(path: str) -> Path:
        return Path(path).expanduser().resolve()

    def read_text(self, path: str) -> str:
        return self._absolute(path).read_text(encoding="utf-8")

    def file_signature(self, path: str) -> dict:
        """Return a cheap signature for external-change polling.

        Includes nanosecond mtime, size, and inode where available so atomic
        replace saves are detected as well as in-place writes. This is only a
        change hint; callers must still compare the actual UTF-8 content before
        replacing a document Source.
        """
        target = self._absolute(path)
        try:
            stat = target.stat()
            if not target.is_file():
                return {"ok": False, "exists": False, "path": str(target)}
            return {
                "ok": True,
                "exists": True,
                "path": str(target),
                "signature": f"{stat.st_mtime_ns}:{stat.st_size}:{getattr(stat, 'st_ino', 0)}",
            }
        except FileNotFoundError:
            return {"ok": True, "exists": False, "path": str(target), "signature": "missing"}
        except OSError as exc:
            return {"ok": False, "exists": False, "path": str(target), "error": str(exc)}

    def _dialog_open(self, file_types: tuple[str, ...], initial_directory: str | None = None) -> str | None:
        try:
            return self._dialog.choose_open_file(file_types, initial_directory)
        except TypeError:
            return self._dialog.choose_open_file(file_types)  # compatibility with older adapters/tests

    def _dialog_save(self, default_name: str, file_types: tuple[str, ...], initial_directory: str | None = None) -> str | None:
        try:
            return self._dialog.choose_save_file(default_name, file_types, initial_directory)
        except TypeError:
            return self._dialog.choose_save_file(default_name, file_types)  # compatibility

    def _dialog_directory(self, initial_directory: str | None = None) -> str | None:
        chooser = getattr(self._dialog, "choose_directory", None)
        if not callable(chooser):
            return None
        try:
            return chooser(initial_directory)
        except TypeError:
            return chooser()

    def choose_open_path(self, file_types=None, initial_directory: str | None = None) -> str | None:
        target = self._dialog_open(tuple(file_types or self.FILE_TYPES), initial_directory)
        if not target:
            return None
        return str(self._absolute(target))

    def choose_save_path(self, default_name: str, file_types=None, initial_directory: str | None = None) -> str | None:
        return self._dialog_save(
            default_name or "untitled",
            tuple(file_types or self.FILE_TYPES),
            initial_directory,
        )

    def choose_directory(self, initial_directory: str | None = None) -> str | None:
        target = self._dialog_directory(initial_directory)
        if not target:
            return None
        resolved = self._absolute(target)
        return str(resolved if resolved.is_dir() else resolved.parent)

    def list_markdown_files(self, directory: str, *, limit: int = 200, recursive: bool = False) -> list[dict]:
        """List supported text files, recursively only for an explicit workspace."""
        resolved = self._absolute(directory)
        if not resolved.is_dir():
            return []
        allowed = {".md", ".markdown", ".txt", ".docx", ".docm", ".pdf"}
        items = []
        # Walk without following directory symlinks or descending into hidden/cache folders.
        # Keep the cap during discovery, not after reading every document on disk.
        import os
        for folder, dirs, names in os.walk(resolved, followlinks=False):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".") and d not in
                              {"node_modules", "__pycache__", "venv", ".venv"} and
                              not (Path(folder) / d).is_symlink()), key=str.casefold) if recursive else []
            for name in sorted(names, key=str.casefold):
                child = Path(folder) / name
                if child.is_symlink() or child.suffix.lower() not in allowed or not child.is_file():
                    continue
                entry = (self.document_entry(str(child)) if child.suffix.lower() in {".md", ".markdown", ".txt"}
                         else {"name": child.name, "filename": child.name, "path": str(child.resolve()),
                               "title": child.stem, "modifiedAt": child.stat().st_mtime * 1000,
                               "importOnly": True})
                entry["relativePath"] = child.relative_to(resolved).as_posix()
                items.append(entry)
                if len(items) >= max(1, int(limit)):
                    return items
        return items

    def workspace_path(self, directory: str, path: str, *, allow_root: bool = False) -> Path:
        """Bound all tree operations to an existing, non-symlink workspace path."""
        root = self._absolute(directory)
        raw = Path(path).expanduser().absolute()
        target = raw.resolve()
        if not root.is_dir() or (target != root and root not in target.parents):
            raise ValueError("只能操作工作空间内的路径")
        if target == root and not allow_root:
            raise ValueError("不能移动、改名或删除工作空间根目录")
        if not target.exists():
            raise ValueError("路径不存在")
        # Do not let symlink aliases address a different entry than the tree shows.
        for part in (raw, *raw.parents):
            if part.is_symlink():
                raise ValueError("不支持通过符号链接操作文件")
            if part == root:
                break
        return target

    @staticmethod
    def workspace_name(name: str) -> str:
        value = str(name or "").strip()
        invalid = '<>:"/\\|?*'
        reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                    *(f"LPT{i}" for i in range(1, 10))}
        if (not value or value in {".", ".."} or value.endswith((".", " "))
                or any(c in invalid or ord(c) < 32 for c in value)
                or value.split(".")[0].upper() in reserved):
            raise ValueError("名称无效，请勿使用路径、系统保留名称或特殊字符")
        return value

    def workspace_children(self, directory: str, path: str | None = None) -> dict:
        folder = self.workspace_path(directory, path or directory, allow_root=True)
        if not folder.is_dir():
            raise ValueError("目标不是文件夹")
        # Immediate children only: expanding a folder never scans its descendants.
        items = []
        import os
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_symlink():
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
                if not is_dir and not entry.is_file(follow_symlinks=False):
                    continue
                suffix = Path(entry.name).suffix.lower()
                items.append({"name": entry.name, "filename": entry.name, "path": entry.path,
                              "kind": "directory" if is_dir else "file",
                              "editable": suffix in {".md", ".markdown", ".txt"},
                              "importOnly": suffix in {".docx", ".docm", ".pdf"}})
        items.sort(key=lambda x: (x["kind"] != "directory", x["name"].casefold()))
        return {"ok": True, "path": str(folder), "entries": items}

    def workspace_create(self, directory: str, parent: str, name: str, kind: str) -> dict:
        folder = self.workspace_path(directory, parent, allow_root=True)
        if not folder.is_dir():
            raise ValueError("目标不是文件夹")
        name = self.workspace_name(name)
        if kind == "file":
            if not Path(name).suffix:
                name += ".md"
            if Path(name).suffix.lower() not in {".md", ".markdown", ".txt"}:
                raise ValueError("新建文档仅支持 Markdown 或文本格式")
        elif kind != "directory":
            raise ValueError("未知新建类型")
        target = folder / name
        if kind == "directory":
            target.mkdir()
        else:
            with target.open("x", encoding="utf-8"):
                pass
        return {"ok": True, "path": str(target), "kind": kind}

    def workspace_rename(self, directory: str, path: str, name: str) -> dict:
        source = self.workspace_path(directory, path)
        name = self.workspace_name(name)
        if source.is_file():
            if not Path(name).suffix and source.suffix:
                name += source.suffix
            if Path(name).suffix.lower() != source.suffix.lower():
                raise ValueError("重命名请保留原扩展名")
        return self.workspace_move(directory, str(source), str(source.parent), name=name)

    def workspace_move(self, directory: str, path: str, parent: str, *, name: str | None = None) -> dict:
        source = self.workspace_path(directory, path)
        folder = self.workspace_path(directory, parent, allow_root=True)
        if not folder.is_dir():
            raise ValueError("目标不是文件夹")
        target = folder / (self.workspace_name(name) if name else source.name)
        if target == source:
            return {"ok": True, "oldPath": str(source), "path": str(source), "unchanged": True}
        if source.is_dir() and (folder == source or source in folder.parents):
            raise ValueError("不能将文件夹移入自身或子目录")
        if target.exists() or target.is_symlink():
            raise FileExistsError("目标已有同名文件或文件夹，不会覆盖")
        # Same-filesystem rename keeps folder contents together and fails safely
        # across devices rather than attempting a partially completed copy/delete.
        source.rename(target)
        return {"ok": True, "oldPath": str(source), "path": str(target)}

    def workspace_add_file(self, directory: str, parent: str) -> dict:
        folder = self.workspace_path(directory, parent, allow_root=True)
        if not folder.is_dir():
            raise ValueError("目标不是文件夹")
        selected = self.choose_open_path(("All files (*.*)",), str(folder))
        if not selected:
            return {"ok": True, "cancelled": True}
        source = Path(selected)
        if not source.is_file():
            raise ValueError("请选择普通文件")
        target = folder / self.workspace_name(source.name)
        # Exclusive creation; a failed copy removes only the new partial file.
        import shutil
        with target.open("xb") as output:
            try:
                with source.open("rb") as input_file:
                    shutil.copyfileobj(input_file, output)
            except Exception:
                output.close()
                target.unlink()
                raise
        return {"ok": True, "path": str(target)}

    def workspace_trash(self, directory: str, path: str) -> dict:
        target = self.workspace_path(directory, path)
        # Never silently fall back to permanent deletion.
        from send2trash import send2trash
        send2trash(str(target))
        return {"ok": True, "path": str(target), "trashed": True}

    def workspace_reveal(self, directory: str, path: str) -> dict:
        target = self.workspace_path(directory, path, allow_root=True)
        import os
        import subprocess
        import sys
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", "/select,", str(target)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target if target.is_dir() else target.parent)])
        return {"ok": True}

    def document_entry(self, path: str) -> dict:
        from weavien.contracts.metadata import document_identity
        target = self._absolute(path)
        try:
            with target.open(encoding='utf-8') as stream:
                prefix = stream.read(16384)
            return {'name': target.name, 'path': str(target), **document_identity(prefix, str(target)),
                    'modifiedAt': target.stat().st_mtime * 1000}
        except (OSError, UnicodeError):
            return {'name': target.name, 'filename': target.name, 'path': str(target), 'title': '', 'unavailable': True}

    def append_note_capsule(self, directory: str, content: str) -> dict:
        """Append one timestamped entry to the workspace's capsule file.

        Never rewrite the existing document; caller must authorize an explicit workspace.
        """
        from datetime import datetime
        text = str(content or "").strip()
        if not text:
            return {"ok": False, "error": "请输入速记内容"}
        if len(text) > 100_000:
            return {"ok": False, "error": "内容过长，请使用普通文档"}
        root = self._absolute(directory)
        if not root.is_dir():
            return {"ok": False, "error": "工作空间不存在"}
        target = root / "笔记胶囊.md"
        if target.is_symlink():
            return {"ok": False, "error": "不支持向符号链接写入速记"}
        timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
        header = f"## {timestamp}\n\n"
        # Leading newline separates the note even when a previous entry lacks one.
        entry = f"\n{header}{text}\n\n---\n"
        try:
            with target.open("a", encoding="utf-8", newline="\n") as stream:
                if stream.tell() == 0:
                    stream.write("# 笔记胶囊\n")
                stream.write(entry)
            return {"ok": True, "path": str(target), "timestamp": timestamp}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def create_markdown_file(self, directory: str, name: str = "新建文档.md") -> dict:
        try:
            root = self._absolute(directory)
            root.mkdir(parents=True, exist_ok=True)
            safe_name = Path(str(name or "新建文档.md").strip()).name
            if not safe_name:
                safe_name = "新建文档.md"
            if not Path(safe_name).suffix:
                safe_name += ".md"
            target = root / safe_name
            if target.exists():
                stem, suffix = target.stem, target.suffix
                index = 2
                while target.exists():
                    target = root / f"{stem} {index}{suffix}"
                    index += 1
            target.write_text("", encoding="utf-8")
            return {"ok": True, "path": str(target.resolve()), "text": ""}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def _workspace_file(self, directory: str, path: str) -> tuple[Path, Path]:
        """Resolve a supported source file strictly inside the active file directory."""
        root = self._absolute(directory)
        target = self._absolute(path)
        if not root.is_dir():
            raise ValueError("当前工作目录不存在")
        if target == root or root not in target.parents:
            raise ValueError("只能操作工作空间内的文件")
        if target.suffix.lower() not in {".md", ".markdown", ".txt", ".docx", ".docm", ".pdf"}:
            raise ValueError("仅支持 Markdown、文本、Word 和 PDF 文件")
        if not target.is_file():
            raise ValueError("目标文件不存在或不是普通文件")
        return root, target

    def rename_markdown_file(self, directory: str, path: str, name: str) -> dict:
        try:
            root, source = self._workspace_file(directory, path)
            requested_name = str(name or "").strip()
            safe_name = Path(requested_name).name
            if not safe_name or safe_name in {".", ".."} or safe_name != requested_name or "\\" in requested_name or "/" in requested_name:
                raise ValueError("文件名不能为空")
            if not Path(safe_name).suffix:
                safe_name += source.suffix or ".md"
            if Path(safe_name).suffix.lower() != source.suffix.lower():
                raise ValueError("重命名不能修改文件类型，请保留原扩展名")
            target = (source.parent / safe_name).resolve()
            if target == source:
                return {"ok": True, "path": str(source), "unchanged": True}
            if target.exists():
                raise FileExistsError("同名文件已存在")
            source.rename(target)
            return {"ok": True, "oldPath": str(source), "path": str(target)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def delete_markdown_file(self, directory: str, path: str) -> dict:
        try:
            _root, target = self._workspace_file(directory, path)
            target.unlink()
            return {"ok": True, "path": str(target)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def read_markdown_text(self, path: str) -> dict:
        """Read an existing Markdown/text file without changing recent-file state.

        This is the side-effect-free read endpoint for background synchronization.
        User-initiated opens continue through ``open_markdown`` and RuntimeBridge,
        which may record the selected path as recent.
        """
        try:
            resolved = self._absolute(path)
            text = resolved.read_text(encoding="utf-8")
            return {"ok": True, "path": str(resolved), "text": text}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def open_markdown(self, path: str | None = None, initial_directory: str | None = None) -> dict:
        target = path or self._dialog_open(self.FILE_TYPES, initial_directory)
        if not target:
            return {"ok": True, "cancelled": True}
        return self.read_markdown_text(target)

    def _write_file(self, path: str, content: str) -> dict:
        """Shared bounded filesystem write; callers own text conversion semantics."""
        try:
            resolved = self._absolute(path)
            resolved.parent.mkdir(parents=True, exist_ok=True)
            resolved.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(resolved)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def save_markdown(self, path: str | None, text: str) -> dict:
        target = str(path or "").strip()
        if not target:
            return self.save_markdown_as(None, text)
        return self._write_file(target, str(text))

    def save_markdown_as(self, current_path: str | None, text: str, initial_directory: str | None = None, suggested_name: str | None = None) -> dict:
        from weavien.contracts.metadata import suggested_filename
        default_name = Path(current_path).name if current_path else suggested_filename(text, {'title': suggested_name or ''})
        target = self.choose_save_path(default_name, self.FILE_TYPES, initial_directory)
        if not target:
            return {"ok": True, "cancelled": True}
        if not Path(target).suffix:
            target += ".md"
        return self.save_markdown(target, text)

    def daily_record(self, directory, day_key, seed="", *, create=False, save_as=False, selected_path=None):
        """Ordinary Markdown I/O; create exclusively and never overwrite a record."""
        from datetime import date
        if date.fromisoformat(str(day_key)).isoformat() != day_key:
            raise ValueError("无效日期")
        if save_as:
            chosen = self.choose_save_path(f"{day_key}.md", self.FILE_TYPES)
            if not chosen:
                return {"ok": True, "cancelled": True}
            target = self._absolute(chosen)
        elif directory:
            root = self._absolute(directory)
            if not root.is_dir():
                raise ValueError("工作空间不存在")
            target = root / "daytaily" / day_key[:7] / f"{day_key}.md"
            for part in (target, *target.parents):
                if part.is_symlink():
                    raise ValueError("每日记录路径不能使用符号链接")
                if part == root:
                    break
        elif selected_path:
            target = self._absolute(selected_path)
        else:
            return {"ok": False, "needsWorkspace": True, "error": "请选择工作空间或另存为"}
        created = False
        if create:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("x", encoding="utf-8") as handle:
                    handle.write(str(seed))
                created = True
            except FileExistsError:
                pass
        exists = target.is_file()
        return {"ok": True, "exists": exists, "created": created, "path": str(target),
                "text": self.read_text(str(target)) if exists else ""}

    def save_content_as(self, default_name: str, content: str, file_types=None) -> dict:
        target = self.choose_save_path(default_name, file_types)
        if not target:
            return {"ok": True, "cancelled": True}
        return self._write_file(target, str(content or ""))
