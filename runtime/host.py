from __future__ import annotations

from pathlib import Path

from services.ai import AIService

from .commands import CommandRegistry
from .events import EventBus
from .exports import ExportRegistry
from .files import FileDialogPort, FileSystemService
from .image_assets import ImageAssetService
from .office import ExternalAppLauncher, OfficeExportService
from .settings import SettingsStore
from .workspace_identity import WorkspaceIdentity


class HostRuntime:
    """Replaceable local Python runtime.

    It owns local/system capabilities only.  It deliberately owns no document
    text, Structure, Presentation or editor state; persistent document truth
    remains exclusively in Weavien Source/DocumentStore.
    """

    def __init__(
        self,
        root: Path,
        *,
        file_dialog: FileDialogPort | None = None,
        app_launcher: ExternalAppLauncher | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.events = EventBus()
        # Legacy compatibility surface. Product commands are owned by PluginRuntime.
        self.commands = CommandRegistry(events=self.events)
        self.settings = SettingsStore(self.root / "settings.json")
        self.workspace_identity = WorkspaceIdentity()
        self.exports = ExportRegistry()
        self.files = FileSystemService(file_dialog)
        self.image_assets = ImageAssetService(self.files)
        self.office = OfficeExportService(self.files, app_launcher)
        self.ai = AIService(self.root / "config" / "ai.json")
        self.settings.on_change(
            lambda path, value: self.events.emit(
                "settings:changed", {"path": path, "value": value}
            )
        )

    def workspace_directory(self) -> str:
        configured = str(self.settings.get("files.workspaceDirectory") or "").strip()
        if not configured:
            return ""
        directory = Path(configured).expanduser().resolve()
        if not directory.is_dir():
            return ""
        # The workspace carries its stable identity with the folder itself.
        self.workspace_identity.ensure(directory)
        return str(directory)

    def set_workspace_directory(self, path: str) -> str:
        directory = Path(path).expanduser().resolve()
        if not directory.is_dir():
            raise ValueError("工作空间目录不存在")
        identity = self.workspace_identity.ensure(directory)
        self.settings.set("files.workspaceDirectory", str(directory))
        self.events.emit("file:workspaceChanged", {
            "directory": str(directory), "workspaceId": identity["workspace_id"],
        })
        return str(directory)

    def clear_workspace_directory(self) -> None:
        self.settings.set("files.workspaceDirectory", "")
        self.events.emit("file:workspaceChanged", {"directory": self.current_directory()})

    def current_directory(self) -> str:
        workspace = self.workspace_directory()
        if workspace:
            return workspace
        configured = str(self.settings.get("files.currentDirectory") or "").strip()
        if configured:
            try:
                resolved = Path(configured).expanduser().resolve()
                if resolved.is_dir():
                    return str(resolved)
            except Exception:
                pass
        return str(self.root)

    def set_current_directory(self, path: str | None) -> str:
        if not path:
            return self.current_directory()
        resolved = Path(path).expanduser().resolve()
        directory = resolved if resolved.is_dir() else resolved.parent
        identity = self.workspace_identity.ensure(directory)
        self.settings.set("files.currentDirectory", str(directory))
        self.events.emit("file:workspaceChanged", {
            "directory": str(directory), "workspaceId": identity["workspace_id"],
        })
        return str(directory)

    def workspace_snapshot(self) -> dict:
        directory = self.current_directory()
        identity = None
        if Path(directory).is_dir() and directory != str(self.root):
            try:
                identity = self.workspace_identity.ensure(directory)
            except ValueError:
                identity = {"error": "workspace_config_invalid"}
        return {"ok": True, "directory": directory, "workspaceDirectory": self.workspace_directory(),
                "workspace": identity,
                "files": self.files.list_markdown_files(directory, recursive=bool(self.workspace_directory())),
                'recentDocuments': [self.files.document_entry(path) for path in self.recent_files()[:12]]}

    def recent_files(self) -> list[str]:
        value = self.settings.get("files.recent")
        return [str(item) for item in value] if isinstance(value, list) else []

    def remember_recent(self, path: str | None, *, limit: int = 12) -> list[str]:
        if not path:
            return self.recent_files()
        resolved = str(Path(path).expanduser().resolve())
        recent = [item for item in self.recent_files() if item != resolved]
        recent.insert(0, resolved)
        recent = recent[: max(1, int(limit))]
        if not self.workspace_directory():
            self.set_current_directory(resolved)
        self.settings.set("files.recent", recent)
        self.events.emit("file:recentChanged", {"files": recent})
        return recent

    def clear_recent_files(self) -> list[str]:
        recent: list[str] = []
        self.settings.set("files.recent", recent)
        self.events.emit("file:recentChanged", {"files": recent})
        return recent
