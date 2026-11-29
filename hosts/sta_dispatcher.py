"""Bounded, host-neutral scheduling of operations that require a GUI STA."""
from __future__ import annotations

import threading
import uuid
from concurrent.futures import Future
from hosts.p3_3_diagnostics import current_request_id, emit, new_id


class StaDispatcher:
    """Marshal selected callbacks onto one UI thread without touching controls here.

    `post` must enqueue the callback (for WinForms, use Control.BeginInvoke).
    `is_ui_thread` must inspect thread affinity only. Business work must not be
    routed through this dispatcher.
    """

    def __init__(self, post, is_ui_thread, *, timeout_seconds: float = 180.0,
                 max_pending: int = 32):
        self._post = post
        self._is_ui_thread = is_ui_thread
        self._timeout = max(0.1, min(float(timeout_seconds), 300.0))
        self._slots = threading.BoundedSemaphore(max(1, int(max_pending)))
        self._lock = threading.RLock()
        self._pending: dict[str, tuple[threading.Event, dict, dict]] = {}
        self._closed = False

    def invoke(self, callback, *, timeout: float | None = None, operation: str = "sta.invoke"):
        if not callable(callback):
            raise TypeError("callback must be callable")
        outer_request_id = current_request_id()
        dispatch_id = new_id("sta")
        with self._lock:
            if self._closed:
                emit("sta_dispatcher", operation, "rejected_closed", request_id=outer_request_id,
                     dispatch_id=dispatch_id, result="dispatcher_closed")
                raise RuntimeError("STA dispatcher is closed")
        if self._is_ui_thread():
            emit("sta_dispatcher", operation, "executing_inline", request_id=outer_request_id,
                 dispatch_id=dispatch_id)
            try:
                value = callback()
                emit("sta_dispatcher", operation, "completed_inline", request_id=outer_request_id,
                     dispatch_id=dispatch_id, result="ok")
                return value
            except BaseException as error:
                emit("sta_dispatcher", operation, "failed_inline", request_id=outer_request_id,
                     dispatch_id=dispatch_id, result="exception", exception=error, include_stack=True)
                raise
        if not self._slots.acquire(blocking=False):
            emit("sta_dispatcher", operation, "rejected_capacity", request_id=outer_request_id,
                 dispatch_id=dispatch_id, result="busy")
            raise RuntimeError("STA dispatcher is busy")
        request_id = dispatch_id
        completed = threading.Event()
        state = {"cancelled": threading.Event(), "started": False, "settled": False}
        result: dict = {}
        with self._lock:
            if self._closed:
                self._slots.release()
                emit("sta_dispatcher", operation, "rejected_closed", request_id=outer_request_id,
                     dispatch_id=dispatch_id, result="dispatcher_closed")
                raise RuntimeError("STA dispatcher is closed")
            self._pending[request_id] = (completed, result, state)
        emit("sta_dispatcher", operation, "enqueued", request_id=outer_request_id,
             dispatch_id=dispatch_id, result="queued")

        def run_on_ui():
            with self._lock:
                if state["cancelled"].is_set():
                    if not state["settled"]:
                        state["settled"] = True
                        self._pending.pop(request_id, None)
                        self._slots.release()
                        completed.set()
                    emit("sta_dispatcher", operation, "cancelled_before_execution",
                         request_id=outer_request_id, dispatch_id=dispatch_id, result="cancelled")
                    return
                state["started"] = True
            emit("sta_dispatcher", operation, "execution_started", request_id=outer_request_id,
                 dispatch_id=dispatch_id, result="running")
            try:
                result["value"] = callback()
            except BaseException as error:
                result["error"] = error
                emit("sta_dispatcher", operation, "execution_failed", request_id=outer_request_id,
                     dispatch_id=dispatch_id, result="exception", exception=error, include_stack=True)
            else:
                emit("sta_dispatcher", operation, "execution_completed", request_id=outer_request_id,
                     dispatch_id=dispatch_id, result="ok")
            finally:
                with self._lock:
                    if not state["settled"]:
                        state["settled"] = True
                        self._pending.pop(request_id, None)
                        self._slots.release()
                    completed.set()

        try:
            self._post(run_on_ui)
        except Exception:
            with self._lock:
                self._pending.pop(request_id, None)
            self._slots.release()
            emit("sta_dispatcher", operation, "enqueue_failed", request_id=outer_request_id,
                 dispatch_id=dispatch_id, result="exception")
            raise
        wait_for = self._timeout if timeout is None else max(0.1, min(float(timeout), 300.0))
        if not completed.wait(wait_for):
            with self._lock:
                state["cancelled"].set()
                if not state["started"] and not state["settled"]:
                    state["settled"] = True
                    self._pending.pop(request_id, None)
                    self._slots.release()
            emit("sta_dispatcher", operation, "timed_out", request_id=outer_request_id,
                 dispatch_id=dispatch_id, result="timeout")
            raise TimeoutError("STA operation timed out")
        if "error" in result:
            raise result["error"]
        return result.get("value")

    def submit(self, callback, *, timeout: float | None = None) -> Future:
        future = Future()
        def worker():
            try:
                future.set_result(self.invoke(callback, timeout=timeout))
            except BaseException as error:
                future.set_exception(error)
        threading.Thread(target=worker, name="weavien-sta-request", daemon=True).start()
        return future

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            pending = tuple(self._pending.values())
            self._pending.clear()
        for completed, result, state in pending:
            state["cancelled"].set()
            result["error"] = RuntimeError("STA dispatcher closed")
            if not state["started"] and not state["settled"]:
                state["settled"] = True
                self._slots.release()
            completed.set()

