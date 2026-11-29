import unittest

from runtime.commands import Command, CommandRegistry
from runtime.events import EventBus


class LegacyRuntimeCommandTests(unittest.TestCase):
    def test_registered_command_runs_and_unbind_restores_previous_binding(self):
        registry = CommandRegistry()
        calls = []
        original = Command("legacy.test", lambda: calls.append("original"))
        replacement = Command("legacy.test", lambda: calls.append("replacement"))
        registry.register(original)
        unbind = registry.register(replacement)
        registry.run("legacy.test")
        unbind()
        registry.run("legacy.test")
        self.assertEqual(calls, ["replacement", "original"])

    def test_unknown_command_emits_legacy_event_when_event_bus_is_present(self):
        events = EventBus()
        seen = []
        events.on("command:invoke", seen.append)
        registry = CommandRegistry(events=events)
        result = registry.run("legacy.external", "arg")
        self.assertIsNone(result)
        self.assertEqual(seen, [{"id": "legacy.external", "args": ["arg"]}])


if __name__ == "__main__":
    unittest.main()
