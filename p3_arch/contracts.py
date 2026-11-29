"""Host-neutral contracts shared by the P3 bootstrap and adapter prototypes."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Protocol, runtime_checkable
import uuid


PROTOCOL_VERSION = "1.0"


class HostErrorCode(str, Enum):
    UNSUPPORTED = "unsupported"
    INVALID_MESSAGE = "invalid_message"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    CANCELLED = "cancelled"
    INTERNAL = "internal"


@dataclass(frozen=True)
class HostError:
    code: HostErrorCode
    message: str
    retryable: bool = False


@dataclass(frozen=True)
class HostCapability:
    capability_id: str
    version: str
    supported: bool
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True)
class Message:
    version: str
    type: str
    request_id: str
    payload: dict[str, Any]

    @classmethod
    def create(cls, kind: str, payload: dict[str, Any] | None = None,
               request_id: str | None = None) -> "Message":
        if not kind:
            raise ValueError("message type is required")
        return cls(PROTOCOL_VERSION, kind, request_id or f"p3-{uuid.uuid4().hex}", payload or {})

    @classmethod
    def parse(cls, value: Any) -> "Message":
        if not isinstance(value, dict) or value.get("version") != PROTOCOL_VERSION:
            raise ValueError("unsupported message version")
        if not isinstance(value.get("type"), str) or not value["type"]:
            raise ValueError("message type is required")
        if not isinstance(value.get("request_id"), str) or not value["request_id"]:
            raise ValueError("request_id is required")
        if not isinstance(value.get("payload"), dict):
            raise ValueError("payload must be an object")
        return cls(value["version"], value["type"], value["request_id"], value["payload"])


@runtime_checkable
class WindowService(Protocol):
    def minimize(self) -> None: ...
    def maximize(self) -> None: ...
    def restore(self) -> None: ...
    def close(self) -> None: ...
    def get_state(self) -> str: ...
    def set_title(self, title: str) -> None: ...
    def set_size(self, width: int, height: int) -> None: ...
    def get_size(self) -> dict[str, int]: ...
    def focus(self) -> None: ...


@runtime_checkable
class MenuService(Protocol):
    def register_menu(self, key: str, definition: dict[str, Any]) -> None: ...
    def execute_command(self, command: str) -> None: ...
    def update_state(self, key: str, state: dict[str, Any]) -> None: ...


@runtime_checkable
class DialogService(Protocol):
    def open_file(self, filters: str | None = None) -> str | None: ...
    def save_file(self, default_name: str = "", filters: str | None = None) -> str | None: ...
    def select_directory(self) -> str | None: ...
    def show_message(self, text: str) -> None: ...


@runtime_checkable
class ClipboardService(Protocol):
    def read_text(self) -> str: ...
    def write_text(self, value: str) -> None: ...


@runtime_checkable
class WebRuntimeService(Protocol):
    def send_message(self, kind: str, payload: dict[str, Any] | None = None) -> str | None: ...
    def subscribe(self, kind: str, callback: Callable[[Message], None]) -> Callable[[], None]: ...
    def execute_script(self, script: str) -> Any: ...
    def get_runtime_state(self) -> str: ...
    def reload(self) -> None: ...


@runtime_checkable
class LifecycleService(Protocol):
    def on_ready(self, callback: Callable[[], None]) -> Callable[[], None]: ...
    def on_closing(self, callback: Callable[[], None]) -> Callable[[], None]: ...
    def on_closed(self, callback: Callable[[], None]) -> Callable[[], None]: ...
    def dispose(self) -> None: ...


@runtime_checkable
class GUIHost(Protocol):
    """A host exposes capabilities; it never owns document or business data."""
    capabilities: frozenset[str]
    def get_capabilities(self) -> tuple[HostCapability, ...]: ...
    def run(self) -> None: ...
    def close(self) -> None: ...


@runtime_checkable
class DocumentCore(Protocol):
    """Markdown storage stays behind the core's file-first document API."""
    def open_document(self, path: str) -> str: ...
    def save_document(self, path: str, markdown: str) -> None: ...


@runtime_checkable
class AICore(Protocol):
    def request(self, request: dict[str, Any], on_event: Callable[[dict[str, Any]], None]) -> str: ...
    def cancel(self, task_id: str) -> None: ...


@runtime_checkable
class WorkspaceCore(Protocol):
    def list_resources(self, query: dict[str, Any]) -> list[dict[str, Any]]: ...


@runtime_checkable
class RAGCore(Protocol):
    def retrieve(self, query: str, limit: int = 10) -> list[dict[str, Any]]: ...


@runtime_checkable
class PluginCore(Protocol):
    def dispatch(self, plugin_id: str, command: str, payload: dict[str, Any]) -> Any: ...


@runtime_checkable
class EditorAdapter(Protocol):
    """The editor owns selection/cursor/scroll/transactions, never persistence."""
    def set_document(self, markdown: str) -> None: ...
    def get_document(self) -> str: ...
    def get_selection(self) -> dict[str, Any]: ...
    def replace_selection(self, text: str) -> None: ...
    def insert_content(self, text: str) -> None: ...
    def focus(self) -> None: ...
    def get_editor_state(self) -> dict[str, Any]: ...
    def subscribe(self, callback: Callable[[dict[str, Any]], None]) -> Callable[[], None]: ...

