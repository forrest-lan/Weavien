import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from runtime.bridge import RuntimeBridge


class RuntimeBridgeRecentResultTests(unittest.TestCase):
    def setUp(self):
        self.bridge = RuntimeBridge.__new__(RuntimeBridge)
        self.bridge.host = SimpleNamespace(remember_recent=Mock())

    def test_successful_path_result_updates_recent_and_returns_same_object(self):
        result = {"ok": True, "path": "/tmp/note.md", "extra": 7}
        returned = self.bridge._remember_recent_result(result)
        self.assertIs(returned, result)
        self.bridge.host.remember_recent.assert_called_once_with("/tmp/note.md")

    def test_failed_or_pathless_result_has_no_recent_side_effect(self):
        for result in ({"ok": False, "path": "/tmp/note.md"}, {"ok": True}, None):
            with self.subTest(result=result):
                self.bridge.host.remember_recent.reset_mock()
                self.assertIs(self.bridge._remember_recent_result(result), result)
                self.bridge.host.remember_recent.assert_not_called()


if __name__ == "__main__":
    unittest.main()
