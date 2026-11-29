from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class FileWorkspaceMixin:
    def file_signature(self, path: str):
        return self._safe(self.host.files.file_signature, path)

    def read_markdown_text(self, path: str):
        # Background polling must not update the user's recent-file history.
        return self._safe(self.host.files.read_markdown_text, path)

    def _remember_recent_result(self, result):
        """Apply the shared recent-file side effect to successful file operations."""
        if isinstance(result, dict) and result.get("ok") and result.get("path"):
            self.host.remember_recent(result["path"])
        return result

    def open_markdown(self, path: str | None = None):
        result = self._safe(self.host.files.open_markdown, path, self.host.current_directory())
        return self._remember_recent_result(result)

    def save_markdown(self, path: str | None, text: str):
        result = self._safe(self.host.files.save_markdown, path, text)
        return self._remember_recent_result(result)

    def save_markdown_as(self, current_path: str | None, text: str, suggested_name: str | None = None):
        result = self._safe(self.host.files.save_markdown_as, current_path, text, self.host.current_directory(), suggested_name)
        return self._remember_recent_result(result)

    def recent_files(self):
        return self.host.recent_files()

    def clear_recent_files(self):
        return self.host.clear_recent_files()

    def append_note_capsule(self, content: str):
        workspace = self.host.workspace_directory()
        if not workspace:
            return {"ok": False, "needsWorkspace": True, "error": "请先选择工作空间"}
        result = self._safe(self.host.files.append_note_capsule, workspace, content)
        if result.get("ok"):
            # Quick Capture is a normal Markdown note: notify the existing
            # knowledge index, without waiting for its background worker.
            if self._rag is not None:
                try:
                    self._rag.queue_note_file(result["path"], "笔记胶囊")
                except Exception:
                    logger.exception("Unable to queue capsule note for indexing")
            self.host.events.emit("file:workspaceChanged", {"path": result["path"]})
        return result

    def workspace_snapshot(self):
        return self.host.workspace_snapshot()

    def folder_search_directory(self, document_path=None):
        configured = str(self.host.settings.get("files.currentDirectory") or "").strip()
        if not configured and not document_path:
            return {"ok": True, "needsChoice": True}
        # Read the existing workspace state; never use current_directory()'s
        # application-root fallback as an implicit search authorization.
        source = "workspace" if configured else "document"
        candidate = Path(configured or document_path).expanduser()
        try:
            if not candidate.is_absolute():
                raise ValueError("搜索目录必须为完整的本地路径")
            candidate = candidate.resolve(strict=True)
            if not configured:
                if not candidate.is_file():
                    raise ValueError("当前文档尚未保存或文件不存在")
                candidate = candidate.parent
            if not candidate.is_dir():
                raise ValueError("搜索目录不存在")
            # Check the explicitly resolved directory, without widening scope.
            import os
            with os.scandir(candidate):
                pass
        except PermissionError:
            return {"ok": True, "needsChoice": True, "error": "无法访问搜索目录，请选择其他文件夹"}
        except (OSError, ValueError):
            return {"ok": True, "needsChoice": True, "error": "搜索目录无效或不存在，请选择文件夹"}
        return {"ok": True, "directory": str(candidate), "source": source}

    def folder_search_start(self, query, limit=500, document_path=None):
        scope = self.folder_search_directory(document_path)
        if scope.get("needsChoice"):
            return {"ok": False, "error": scope.get("error") or "请先选择搜索文件夹"}
        return self._safe(self._folder_search.start, Path(scope["directory"]), query, limit)

    def folder_search_poll(self, job_id):
        return self._folder_search.poll(job_id)

    def folder_search_cancel(self, job_id):
        return self._folder_search.cancel(job_id)

    def choose_word_document(self, format="word"):
        """Pick a Word/WPS document; parsing remains a product-plugin command."""
        if format == "pdf":
            types = ("PDF (*.pdf)", "All files (*.*)")
        elif format == "text":
            types = ("Text / Markdown (*.txt;*.md;*.markdown)", "All files (*.*)")
        else:
            types = ("Word Documents (*.docx;*.docm)", "All files (*.*)")
        path = self.host.files.choose_open_path(types, self.host.current_directory())
        if not path:
            return {"ok": True, "cancelled": True, "path": ""}
        return {"ok": True, "cancelled": False, "path": path}

    def choose_knowledge_file(self):
        """Pick a reference file without switching Workspace or editing it."""
        types = ("Knowledge files (*.md;*.markdown;*.txt;*.docx;*.docm;*.pdf)", "All files (*.*)")
        selected = self.host.files.choose_open_path(types, self.host.current_directory())
        if not selected:
            return {"ok": True, "cancelled": True, "path": ""}
        candidate = Path(selected).expanduser().resolve(strict=True)
        if not candidate.is_file() or candidate.suffix.lower() not in {".md", ".markdown", ".txt", ".docx", ".docm", ".pdf"}:
            return {"ok": False, "error": "仅支持 Markdown、TXT、DOCX、DOCM、PDF"}
        return {"ok": True, "cancelled": False, "path": str(candidate)}

    def choose_knowledge_directory(self):
        """Choose a knowledge source folder without changing the active workspace."""
        selected = self.host.files.choose_directory(self.host.current_directory())
        if not selected:
            return {"ok": True, "cancelled": True, "directory": ""}
        candidate = Path(selected).expanduser().resolve()
        if not candidate.is_dir():
            return {"ok": False, "error": "所选路径不是有效文件夹"}
        return {"ok": True, "directory": str(candidate)}

    def choose_working_directory(self):
        selected = self.host.files.choose_directory(self.host.current_directory())
        if not selected:
            return {"ok": True, "cancelled": True, "directory": self.host.current_directory()}
        return self._safe(self._activate_workspace, selected)

    def _activate_workspace(self, selected):
        directory = self.host.set_workspace_directory(selected)
        if self._rag is not None and hasattr(self._rag, "refresh_workspace"):
            refreshed = self._rag.refresh_workspace()
            if not refreshed.get("ok", False):
                logger.warning("workspace RAG refresh failed: %s", refreshed)
        return self.host.workspace_snapshot()

    def use_document_folder_as_workspace(self, path: str):
        """Opt-in: use the containing folder of an existing local document."""
        return self._safe(self._use_document_folder_as_workspace, path)

    def _use_document_folder_as_workspace(self, path: str):
        candidate = Path(str(path or "")).expanduser()
        if not candidate.is_absolute() or not candidate.is_file():
            raise ValueError("请先打开或保存一个本地文件")
        return self._activate_workspace(str(candidate.resolve().parent))

    def leave_workspace(self):
        return self._safe(self._leave_workspace)

    def _leave_workspace(self):
        self.host.clear_workspace_directory()
        if self._rag is not None and hasattr(self._rag, "refresh_workspace"):
            self._rag.refresh_workspace()
        return self.host.workspace_snapshot()

    def workspace_tree_snapshot(self):
        return {"ok": True, "workspaceDirectory": self.host.workspace_directory()}

    def workspace_children(self, path=None):
        root = self.host.workspace_directory()
        if not root:
            return {"ok": False, "error": "请先选择工作空间"}
        return self._safe(self.host.files.workspace_children, root, path)

    def workspace_operation(self, operation, path, value=None):
        """Reuse the filesystem service; this bridge never owns document Source."""
        root = self.host.workspace_directory()
        if not root:
            return {"ok": False, "error": "请先选择工作空间"}
        if operation == "choose_move_target":
            def choose():
                selected = self.host.files.choose_directory(root)
                if not selected:
                    return {"ok": True, "cancelled": True}
                target = self.host.files.workspace_path(root, selected, allow_root=True)
                return {"ok": True, "path": str(target)}
            return self._safe(choose)
        actions = {
            "create_file": lambda: self.host.files.workspace_create(root, path, value, "file"),
            "create_directory": lambda: self.host.files.workspace_create(root, path, value, "directory"),
            "rename": lambda: self.host.files.workspace_rename(root, path, value),
            "move": lambda: self.host.files.workspace_move(root, path, value),
            "add_file": lambda: self.host.files.workspace_add_file(root, path),
            "trash": lambda: self.host.files.workspace_trash(root, path),
            "reveal": lambda: self.host.files.workspace_reveal(root, path),
        }
        if operation not in actions:
            return {"ok": False, "error": "未知文件操作"}
        result = self._safe(actions[operation])
        if result.get("ok") and not result.get("cancelled") and operation != "reveal":
            # Preserve recent-file ordering while remapping renamed descendants.
            old = result.get("oldPath") if operation in {"rename", "move"} else None
            removed = result.get("path") if operation == "trash" else None
            recent = []
            for item in self.host.recent_files():
                candidate = Path(item)
                if removed and (candidate == Path(removed) or Path(removed) in candidate.parents):
                    continue
                if old and (candidate == Path(old) or Path(old) in candidate.parents):
                    candidate = Path(result["path"]) / candidate.relative_to(old)
                recent.append(str(candidate))
            self.host.settings.set("files.recent", recent)
            self.host.events.emit("file:workspaceChanged", result)
            self.host.events.emit("file:recentChanged", {"files": recent})
        return result

    def save_content_as(self, default_name: str, content: str, file_types=None):
        return self._safe(self.host.files.save_content_as, default_name, content, file_types)

    def image_asset_import_file(self, document_path):
        return self._safe(self.host.image_assets.import_file, document_path)

    def image_asset_import_data(self, document_path, base64_data, name="图片"):
        return self._safe(self.host.image_assets.import_base64, document_path, base64_data, name)
