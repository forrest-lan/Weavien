"""Minimal provider contract shared by every AI transport.

Providers generate model output only.  They never receive editor or document
mutation objects; task semantics and proposal application remain above this
layer in :class:`AIService` and the shell.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Callable, Iterable, Protocol


CancelCheck = Callable[[], bool]


@dataclass(frozen=True)
class ProviderCapabilities:
    chat: bool = True
    streaming: bool = True
    completion: bool = True
    cancellation: str = "cooperative"
    health: bool = True
    model_listing: bool = True
    tool_calling: bool | None = None
    shutdown: bool = True

    def public_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ModelCapabilities:
    model_id: str
    text_input: bool = True
    vision_input: bool = False
    json_output: bool = False
    tool_calling: bool = False
    context_window: int | None = None

    def public_dict(self) -> dict[str, Any]:
        return asdict(self)


class ProviderError(RuntimeError):
    """Stable, user-safe provider failure."""

    def __init__(self, code: str, message: str, *, category: str = "provider", retryable: bool = False):
        super().__init__(message)
        self.code = str(code)
        self.category = str(category)
        self.retryable = bool(retryable)

    def public_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "category": self.category,
            "message": str(self),
            "retryable": self.retryable,
        }


class AIProvider(Protocol):
    id: str

    @property
    def loaded(self) -> bool: ...
    def chat(self, messages, *, temperature=None, max_tokens=2048) -> str: ...
    def stream(self, messages, *, request_id: str, cancelled: CancelCheck,
               temperature=None, max_tokens=2048) -> Iterable[str]: ...
    def complete(self, prompt: str, *, max_tokens=2048) -> str: ...
    def complete_with_tools(self, messages, *, tools, max_tokens=1024,
                            cancelled: CancelCheck = lambda: False,
                            request_id: str | None = None): ...
    def cancel(self, request_id: str) -> bool: ...
    def health(self) -> dict[str, Any]: ...
    def list_models(self) -> list[dict[str, Any]]: ...
    def capabilities(self) -> dict[str, Any]: ...
    def shutdown(self) -> None: ...


def public_error(exc: BaseException) -> ProviderError:
    """Map internal exceptions without exposing model paths or configuration."""
    if isinstance(exc, ProviderError):
        return exc
    if isinstance(exc, FileNotFoundError):
        return ProviderError("model_not_found", "AI 模型文件不存在或不可访问", category="configuration")
    if isinstance(exc, ImportError):
        return ProviderError("provider_dependency_missing", "本地 AI 运行依赖不可用", category="configuration")
    if isinstance(exc, ValueError):
        return ProviderError("invalid_request", str(exc), category="request")
    return ProviderError("provider_failed", "AI Provider 执行失败，请查看本地日志", retryable=False)
