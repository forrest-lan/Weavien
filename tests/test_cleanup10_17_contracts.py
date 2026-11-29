"""Behavior contracts for 10.17's file-write and stream queue refactors."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from runtime.bridge import RuntimeBridge
from runtime.files import FileSystemService


class FileWriteContracts(unittest.TestCase):
    def test_markdown_and_generic_write_preserve_text_semantics(self):
        with tempfile.TemporaryDirectory() as folder:
            service = FileSystemService()
            markdown = Path(folder) / "子目录" / "x.md"
            result = service.save_markdown(str(markdown), None)
            self.assertTrue(result["ok"])
            self.assertEqual(markdown.read_text(encoding="utf-8"), "None")
            plain = Path(folder) / "b.txt"
            service.choose_save_path = Mock(return_value=str(plain))
            result = service.save_content_as("b.txt", None)
            self.assertTrue(result["ok"])
            self.assertEqual(plain.read_text(encoding="utf-8"), "")

    def test_markdown_save_as_keeps_suffix_and_cancellation(self):
        with tempfile.TemporaryDirectory() as folder:
            service = FileSystemService()
            chosen = Path(folder) / "newname"
            service.choose_save_path = Mock(return_value=str(chosen))
            result = service.save_markdown_as(None, "内容")
            self.assertTrue(result["ok"])
            self.assertEqual(Path(result["path"]).suffix, ".md")
            self.assertEqual(chosen.with_suffix(".md").read_text(encoding="utf-8"), "内容")
            service.choose_save_path = Mock(return_value=None)
            self.assertEqual(service.save_markdown_as(None, "text"), {"ok": True, "cancelled": True})

    def test_write_errors_are_reported_as_data(self):
        with tempfile.TemporaryDirectory() as folder:
            service = FileSystemService()
            blocked = Path(folder) / "directory.md"
            blocked.mkdir()
            result = service.save_markdown(str(blocked), "text")
            self.assertFalse(result["ok"])
            self.assertIn("error", result)

    def test_open_remains_side_effect_free_read(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.md"
            file.write_text("你好\\(x\\)", encoding="utf-8")
            service = FileSystemService()
            self.assertEqual(service.open_markdown(str(file)), service.read_markdown_text(str(file)))


class EventQueueContracts(unittest.TestCase):
    def test_adjacent_deltas_merge_but_other_events_preserve_order(self):
        items = [
            {"name": "ai:stream", "payload": {"id": "a", "type": "delta", "text": "你"}},
            {"name": "ai:stream", "payload": {"id": "a", "type": "delta", "text": "好"}},
            {"name": "settings:changed", "payload": {"path": "test"}},
            {"name": "ai:stream", "payload": {"id": "a", "type": "delta", "text": "!"}},
            {"name": "ai:stream", "payload": {"id": "b", "type": "delta", "text": "b"}},
            {"name": "ai:stream", "payload": {"id": "a", "type": "done", "text": "你好!"}},
        ]
        result = RuntimeBridge._coalesce_events(items)
        self.assertEqual(len(result), 5)
        self.assertEqual([x["name"] for x in result], ["ai:stream", "settings:changed", "ai:stream", "ai:stream", "ai:stream"])
        self.assertEqual(result[0]["payload"]["text"], "你好")
        self.assertEqual(result[2]["payload"]["text"], "!")

    def test_coalesce_does_not_mutate_shared_event_payloads(self):
        first = {"name": "ai:stream", "payload": {"id": "x", "type": "delta", "text": "一"}}
        second = {"name": "ai:stream", "payload": {"id": "x", "type": "delta", "text": "二"}}
        original_payload = first["payload"]
        result = RuntimeBridge._coalesce_events([first, second])
        self.assertEqual(result[0]["payload"]["text"], "一二")
        self.assertEqual(first["payload"]["text"], "一")
        self.assertIs(first["payload"], original_payload)
        self.assertEqual(second["payload"]["text"], "二")
        self.assertIsNot(result[0]["payload"], original_payload)
        self.assertEqual(RuntimeBridge._coalesce_events([first, second])[0]["payload"]["text"], "一二")

    def test_coalesce_maintains_boundaries_and_non_delta_identity(self):
        a = {"name": "ai:stream", "payload": {"id": "x", "type": "delta", "text": "a"}}
        b = {"name": "ai:stream", "payload": {"id": "y", "type": "delta", "text": "b"}}
        done = {"name": "ai:stream", "payload": {"id": "x", "type": "done"}}
        setting = {"name": "settings:changed", "payload": {"mode": "test"}}
        self.assertEqual(RuntimeBridge._coalesce_events([a, b, done, setting]), [a, b, done, setting])

    def test_poll_clears_pending_once(self):
        bridge = RuntimeBridge.__new__(RuntimeBridge)
        bridge._pending_lock = threading.Lock()
        bridge._pending = [{"name": "file:recentChanged", "payload": {"files": []}}]
        self.assertEqual(len(bridge.poll_events()), 1)
        self.assertEqual(bridge.poll_events(), [])


if __name__ == "__main__":
    unittest.main()
