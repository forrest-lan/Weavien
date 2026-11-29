"""P3 next-batch contracts. These are prototypes, not production adapters."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, runtime_checkable


@dataclass(frozen=True)
class FileIdentity:
    """Opaque stable file identity; implementations keep native paths private."""
    document_id: str
    uri: str
    display_name: str


@dataclass(frozen=True)
class DocumentVersion:
    """Opaque optimistic-concurrency token plus content digest."""
    token: str
    sha256: str


@dataclass(frozen=True)
class DocumentSnapshot:
    identity: FileIdentity
    markdown: str
    version: DocumentVersion
    read_only: bool = False


@dataclass(frozen=True)
class DocumentUpdate:
    identity: FileIdentity
    editor_session_id: str
    editor_revision: str
    is_dirty: bool


@dataclass(frozen=True)
class ExternalChange:
    identity: FileIdentity
    old_version: DocumentVersion
    observed_version: DocumentVersion


@dataclass(frozen=True)
class DocumentCapabilities:
    names: frozenset[str] = frozenset({"read", "save", "revision_check"})
    def supports(self, capability: str) -> bool: return capability in self.names


class DocumentConflictError(RuntimeError):
    def __init__(self, expected: DocumentVersion, actual: DocumentVersion):
        self.expected, self.actual = expected, actual
        super().__init__("document changed on disk since it was read")


class CapabilityUnavailable(RuntimeError):
    def __init__(self, capability: str):
        self.capability = capability
        super().__init__(f"capability is unavailable: {capability}")


@runtime_checkable
class DocumentService(Protocol):
    """Persists Markdown and identifies revisions; never stores editor state."""
    def get_capabilities(self) -> DocumentCapabilities: ...
    def read(self, identity: FileIdentity) -> DocumentSnapshot: ...
    def save(self, identity: FileIdentity, markdown: str,
             expected_version: DocumentVersion) -> DocumentSnapshot: ...
    def notify_content_update(self, update: DocumentUpdate) -> None: ...
    def watch(self, identity: FileIdentity,
              callback: Callable[[ExternalChange], None]) -> Callable[[], None]: ...


@dataclass(frozen=True)
class Selection:
    anchor: int
    head: int
    coordinate_unit: str = "utf16-code-unit"


@dataclass(frozen=True)
class EditorCapabilities:
    names: frozenset[str] = frozenset()
    metadata: dict[str, Any] = field(default_factory=dict)
    def supports(self, capability: str) -> bool: return capability in self.names


@dataclass(frozen=True)
class EditorChange:
    session_id: str
    revision: str
    dirty: bool


@dataclass(frozen=True)
class SelectionChange:
    session_id: str
    selection: Selection


@runtime_checkable
class EditorAdapter(Protocol):
    """Base editor contract. Content buffer/state remain in the editor."""
    def mount(self, surface_ref: str, initial_content: str) -> None: ...
    def unmount(self) -> None: ...
    def get_content(self) -> str: ...
    def focus(self) -> None: ...
    def get_capabilities(self) -> EditorCapabilities: ...
    def on_content_change(self, callback: Callable[[EditorChange], None]) -> Callable[[], None]: ...


@runtime_checkable
class SelectionEditor(Protocol):
    """Optional capability: selection coordinates and change subscription."""
    def get_selection(self) -> Selection: ...
    def set_selection(self, selection: Selection) -> None: ...
    def on_selection_change(self, callback: Callable[[SelectionChange], None]) -> Callable[[], None]: ...


@runtime_checkable
class TransactionEditor(Protocol):
    """Optional capability: apply editor-native transactions via a neutral operation."""
    def apply_transaction(self, operation: dict[str, Any]) -> str: ...


@dataclass(frozen=True)
class GUIHostCapabilities:
    names: frozenset[str]
    def supports(self, capability: str) -> bool: return capability in self.names


@runtime_checkable
class GUIHostPresentation(Protocol):
    def get_capabilities(self) -> GUIHostCapabilities: ...
    def present_document(self, title: str, dirty: bool) -> None: ...
    def report_unavailable(self, capability: str) -> None: ...
    def report_external_change(self, conflicted: bool) -> None: ...


@runtime_checkable
class WebPresentation(Protocol):
    def show_surface(self, route: str, surface_ref: str) -> None: ...
    def apply_theme_tokens(self, tokens: dict[str, str]) -> None: ...


@runtime_checkable
class EditorPresentation(Protocol):
    def create_surface(self, editor_id: str) -> str: ...
    def apply_editor_theme(self, editor_id: str, tokens: dict[str, str]) -> None: ...

