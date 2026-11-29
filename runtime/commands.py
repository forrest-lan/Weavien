from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Command:
    id: str
    run: Callable[..., Any]
    label: str | None = None
    shortcut: str | None = None
    enabled: Callable[[], bool] | None = None


class CommandRegistry:
    """Legacy host command metadata/dispatch retained for compatibility.

    New product commands belong to PluginRuntime contributions. This registry
    remains exported because HostRuntime is a public runtime surface; do not
    add new product command registrations here. Removal requires an explicit
    compatibility decision and a separate migration.
    """

    def __init__(self, events=None) -> None:
        self._commands: dict[str, Command] = {}
        self._events = events

    def register(self, command: Command) -> Callable[[], None]:
        if not command.id or not callable(command.run):
            raise TypeError("command must have id and callable run")
        previous = self._commands.get(command.id)
        self._commands[command.id] = command

        def unbind() -> None:
            if self._commands.get(command.id) is command:
                if previous is None: self._commands.pop(command.id, None)
                else: self._commands[command.id] = previous
        return unbind

    def run(self, command_id: str, *args, **kwargs) -> Any:
        command = self._commands.get(str(command_id))
        if command is None:
            if self._events is not None:
                self._events.emit("command:invoke", {"id": str(command_id), "args": list(args)})
                return None
            raise KeyError(command_id)
        if command.enabled and not command.enabled(): return None
        return command.run(*args, **kwargs)

    def list(self) -> list[dict[str, Any]]:
        return [{"id": item.id, "label": item.label, "shortcut": item.shortcut}
                for item in self._commands.values()]
