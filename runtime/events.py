from __future__ import annotations

from typing import Any, Callable


class EventBus:
    """Host-neutral runtime pub/sub. A failing listener cannot break dispatch."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[Any], None]]] = {}

    def on(self, name: str, handler: Callable[[Any], None]) -> Callable[[], None]:
        if not callable(handler):
            raise TypeError("event handler must be callable")
        self._handlers.setdefault(str(name), []).append(handler)

        def off() -> None:
            try:
                self._handlers[str(name)].remove(handler)
            except (KeyError, ValueError):
                pass

        return off

    def emit(self, name: str, payload: Any = None) -> None:
        for handler in tuple(self._handlers.get(str(name), ())):
            try:
                handler(payload)
            except Exception as exc:  # noqa: BLE001
                print(f"[RuntimeEventBus] handler failed on {name}: {exc}")
