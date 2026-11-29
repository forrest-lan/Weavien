"""Minimal P2.2 transport peer for the P3.3 in-process business Runtime.

Business APIs remain in the parent application's existing RuntimeBridge. This
child only maintains the accepted versioned host lifecycle channel; it does not
implement a second business service.
"""
from __future__ import annotations

import json
import sys
import threading

from p2_2_gui_host_api import HostMessage

stopping = threading.Event()
write_lock = threading.Lock()


def emit(kind, payload=None, request_id=None):
    message = HostMessage.create(kind, payload or {}, request_id).as_dict()
    line = json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n"
    with write_lock:
        sys.stdout.buffer.write(line.encode("utf-8"))
        sys.stdout.buffer.flush()


def main():
    emit("host.ready", {"capabilities": ["window.command", "menu.update", "host.ping"]})
    for raw in sys.stdin.buffer:
        if len(raw) > 256 * 1024:
            emit("host.error", {"code": "invalid_message", "message": "oversize input"})
            continue
        try:
            message = HostMessage.parse(json.loads(raw.decode("utf-8", errors="strict"))).as_dict()
        except Exception:
            emit("host.error", {"code": "invalid_message", "message": "invalid JSONL input"})
            continue
        kind, payload = message["type"], message["payload"]
        if kind == "host.shutdown":
            stopping.set()
            break
        if kind == "host.ping":
            emit("host.pong", {"ref_request_id": message["request_id"], "result": "ok"}, message["request_id"])


if __name__ == "__main__":
    main()
