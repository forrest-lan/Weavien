"""Cleanup 10.16: preserve RuntimeBridge stream cancellation semantics."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from runtime.bridge import RuntimeBridge


class StreamCancellationTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.done = threading.Event()

        def emit(name, payload):
            self.events.append((name, payload))
            if payload.get("type") in {"cancelled", "done", "error"}:
                self.done.set()

        self.bridge = RuntimeBridge.__new__(RuntimeBridge)
        self.bridge.host = SimpleNamespace(events=SimpleNamespace(emit=emit))
        self.bridge._ai_lock = threading.Lock()
        self.bridge._ai_cancel = {}

    def test_pre_cancel_preserves_single_cancel_event_and_cleanup(self):
        ready = threading.Event()
        resume = threading.Event()

        def generator():
            ready.set()
            if not resume.wait(3):
                raise RuntimeError("test timeout")
            yield "unused"

        result = self.bridge._start_ai_stream(generator)
        self.assertTrue(ready.wait(3))
        self.assertTrue(self.bridge.ai_cancel(result["id"]))
        resume.set()
        self.assertTrue(self.done.wait(3))
        self.assertEqual([x[1]["type"] for x in self.events], ["started", "cancelled"])
        deadline = time.monotonic() + 3
        while self.bridge.ai_cancel(result["id"]) and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertFalse(self.bridge.ai_cancel(result["id"]))

    def test_normal_stream_preserves_delta_done_protocol(self):
        def generator():
            yield "a"
            yield "b"
            return {"complete": True, "finishReason": "stop"}

        result = self.bridge._start_ai_stream(generator)
        self.assertTrue(self.done.wait(3))
        self.assertEqual([x[1]["type"] for x in self.events], ["started", "delta", "delta", "done"])
        self.assertEqual(self.events[-1][1]["text"], "ab")
        self.assertEqual(self.events[-1][1]["id"], result["id"])
        self.assertTrue(self.events[-1][1]["complete"])


if __name__ == "__main__":
    unittest.main()
