from __future__ import annotations

from weavien.contracts import BehaviorPort, EditorBehavior


class StaticBehaviorProvider(BehaviorPort):
    def __init__(self, behavior: EditorBehavior | None = None) -> None:
        self._behavior = behavior or EditorBehavior()

    def current(self) -> EditorBehavior:
        return self._behavior
