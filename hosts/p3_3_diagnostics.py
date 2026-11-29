"""Small, opt-in lifecycle trace for the P3.3 isolated migration copy.

Events deliberately exclude request arguments, document text, clipboard data,
AI prompts, dialog paths, and WebView message payloads.
"""
from __future__ import annotations

import contextvars
import json
import os
import threading
import traceback
import uuid
from datetime import datetime
from pathlib import Path

_request_id = contextvars.ContextVar("p3_3_request_id", default=None)
_lock = threading.Lock()


def current_request_id():
    return _request_id.get()


def request_scope(request_id):
    return _request_id.set(str(request_id))


def reset_request_scope(token):
    _request_id.reset(token)


def emit(component, operation, lifecycle, *, result=None, request_id=None,
         dispatch_id=None, target_pid=None, child_pid=None, exit_code=None,
         exception=None, include_stack=False, **safe_fields):
    """Append non-content metadata when WEAVIEN_P3_3_DIAGNOSTICS names a log."""
    destination = os.environ.get("WEAVIEN_P3_3_DIAGNOSTICS")
    if not destination:
        return

    event = {
        "time": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "pid": os.getpid(),
        "thread_id": threading.get_native_id(),
        "request_id": request_id or current_request_id(),
        "component": str(component)[:48],
        "operation": str(operation)[:64],
        "lifecycle": str(lifecycle)[:48],
        "result": None if result is None else str(result)[:64],
    }
    if dispatch_id:
        event["dispatch_id"] = str(dispatch_id)[:64]
    if target_pid is not None:
        event["target_pid"] = int(target_pid)
    if child_pid is not None:
        event["child_pid"] = int(child_pid)
    if exit_code is not None:
        event["exit_code"] = int(exit_code)
    if exception is not None:
        event["exception_type"] = type(exception).__name__
        if include_stack:
            event["stack"] = "".join(traceback.format_exception(
                type(exception), exception, exception.__traceback__
            ))[-6000:]
    # The allowlist prevents accidental inclusion of arbitrary payload values.
    allowed = {"dialog_id", "active_request_id", "phase", "process_kind",
               "thread_name", "webview_kind", "navigation_status", "termination_kind"}
    for key, value in safe_fields.items():
        if key in allowed and value is not None:
            event[key] = str(value)[:128]
    path = Path(destination)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
        with _lock:
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(line)
                stream.flush()
    except Exception:
        # Observability must never change application behavior.
        pass
    return event


def result_code(value):
    if isinstance(value, dict):
        if value.get("error"):
            return str(value["error"])[:64]
        if value.get("cancelled"):
            return "cancelled"
        return "ok" if value.get("ok") is True else "returned"
    return "returned"


def new_id(prefix="p3a1"):
    return f"{prefix}-{uuid.uuid4().hex}"
