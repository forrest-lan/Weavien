from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable, Any


class CommitMode(StrEnum):
    DEBOUNCE = "debounce"
    IMMEDIATE = "immediate"
    EXPLICIT = "explicit"


@dataclass(frozen=True, slots=True)
class CommitPolicy:
    """When a client should offer buffered mutations to the store.

    This contract never controls typing, selection, IME, history, mouse, scroll,
    or measure. Those are editor-interface responsibilities.
    """

    mode: CommitMode = CommitMode.DEBOUNCE
    delay_ms: int = 120

    def __post_init__(self) -> None:
        if self.delay_ms < 0:
            raise ValueError("commit delay must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "delayMs": 0 if self.mode is CommitMode.IMMEDIATE else int(self.delay_ms),
        }


@dataclass(frozen=True, slots=True)
class EditorBehavior:
    commit: CommitPolicy = field(default_factory=CommitPolicy)
    exact_presentation_revision: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "commit": self.commit.to_dict(),
            "presentation": {"exactRevision": bool(self.exact_presentation_revision)},
        }


@runtime_checkable
class BehaviorPort(Protocol):
    def current(self) -> EditorBehavior: ...
