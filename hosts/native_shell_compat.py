"""Explicit compatibility boundary for the legacy NativeShellAPI contract.

The adapter exposes a fixed allowlist and never resolves caller-supplied method
names against arbitrary Python objects. It is transport-neutral; GUI operations
must be injected through existing host ports by the composition root.
"""
from __future__ import annotations

import inspect
import json
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable

from hosts.native_shell_api import NativeShellAPI
from hosts.p3_3_diagnostics import emit, request_scope, reset_request_scope, result_code


@dataclass(frozen=True)
class Endpoint:
    name: str
    capability: str
    permission: str


_ENDPOINT_GROUPS = {
    "window": "window_chrome",
    "dialog": "choose_working_directory choose_knowledge_directory choose_knowledge_file choose_word_document save_content_as ai_choose_model",
    "document": "file_signature read_markdown_text open_markdown save_markdown save_markdown_as image_asset_import_file image_asset_import_data workspace_snapshot workspace_tree_snapshot workspace_children workspace_operation leave_workspace recent_files clear_recent_files folder_search_directory folder_search_start folder_search_poll folder_search_cancel append_note_capsule daily_plan_open daily_plan_write daily_record_snapshot daily_record_history export_docx render_official_preview render_print_html export_html export_pdf export_list",
    "daily_templates": "daily_template_list daily_template_read daily_template_save daily_template_delete daily_template_set_default daily_template_apply daily_template_open_in_editor daily_template_editor_complete daily_template_manager_state open_daily_template_window",
    "settings": "settings_snapshot settings_get settings_set settings_update settings_reset",
    "ai": "ai_status ai_config_snapshot ai_config_update ai_test_connection ai_stream_task ai_cancel open_template_editor ai_template_list ai_template_save ai_template_delete",
    "ofes": "ofes_presentation ofes_action ofes_collaboration_plan ofes_collaboration_execute ofes_collaboration_start ofes_collaboration_status ofes_durable_lab_run",
    "plugin_capability": "capability_discover capability_invoke",
    "events": "poll_events",
}
_ENDPOINTS = {
    name: Endpoint(name, group, f"weavien.{group}")
    for group, names in _ENDPOINT_GROUPS.items()
    for name in names.split()
}
if len(_ENDPOINTS) != 71:
    raise RuntimeError(f"NativeShellAPI endpoint registry drift: expected 71, found {len(_ENDPOINTS)}")

_MAX_ARGS = 256
_MAX_TEXT = 8 * 1024 * 1024
_MAX_INFLIGHT = 32


class NativeShellCompatibilityAdapter:
    """Calls only the 71 registered legacy endpoints through a fixed facade."""

    def __init__(self, api: NativeShellAPI, *, capabilities=None, workers: int = 4):
        if not isinstance(api, NativeShellAPI):
            raise TypeError("api must be the existing NativeShellAPI facade")
        self._api = api
        # The handler table is built once from constant names, never from input.
        self._handlers: dict[str, Callable[..., Any]] = {
            name: getattr(api, name) for name in _ENDPOINTS
        }
        self._capabilities = frozenset(capabilities if capabilities is not None
                                       else (item.capability for item in _ENDPOINTS.values()))
        self._executor = ThreadPoolExecutor(max_workers=max(1, min(int(workers), 8)),
                                            thread_name_prefix="weavien-host-api")
        self._slots = threading.BoundedSemaphore(_MAX_INFLIGHT)
        self._closed = False
        self._lock = threading.RLock()
        self._subscribers: dict[str, dict[str, Callable[[dict], None]]] = {}
        self._event_stop = threading.Event()
        self._event_thread: threading.Thread | None = None

    @property
    def endpoint_names(self) -> tuple[str, ...]:
        return tuple(_ENDPOINTS)

    def discover(self) -> list[dict[str, Any]]:
        return [{"name": item.name, "capability": item.capability,
                 "permission": item.permission, "available": item.capability in self._capabilities}
                for item in _ENDPOINTS.values()]

    def invoke(self, name: str, args: list[Any] | None = None, *, request_id: str | None = None) -> Any:
        request_id = str(request_id or uuid.uuid4().hex)
        scope = request_scope(request_id)
        emit("native_shell_api", name, "request_received", request_id=request_id)
        result = None
        try:
            result = self._invoke_registered(name, args, request_id)
            emit("native_shell_api", name, "response_sent", request_id=request_id,
                 result=result_code(result))
            return result
        except BaseException as error:
            emit("native_shell_api", name, "unhandled_exception", request_id=request_id,
                 result="internal_error", exception=error, include_stack=True)
            return self._error("internal_error", request_id)
        finally:
            reset_request_scope(scope)

    def _invoke_registered(self, name: str, args: list[Any] | None, request_id: str) -> Any:
        with self._lock:
            if self._closed:
                return self._error("host_closed", request_id)
        if not isinstance(name, str) or name not in self._handlers:
            return self._error("endpoint_not_registered", request_id)
        endpoint = _ENDPOINTS[name]
        if endpoint.capability not in self._capabilities:
            return self._error("capability_unavailable", request_id,
                               capability=endpoint.capability)
        if args is None:
            args = []
        if not isinstance(args, list) or len(args) > _MAX_ARGS:
            return self._error("invalid_arguments", request_id)
        try:
            encoded = json.dumps(args, ensure_ascii=False, separators=(",", ":"), default=self._reject_non_json)
            if len(encoded.encode("utf-8")) > _MAX_TEXT:
                return self._error("request_too_large", request_id)
            inspect.signature(self._handlers[name]).bind(*args)
            self._validate(name, args)
        except TypeError as error:
            return self._error("invalid_arguments", request_id, detail=str(error)[:160])
        except (ValueError, UnicodeError) as error:
            return self._error("invalid_arguments", request_id, detail=str(error)[:160])
        try:
            return self._handlers[name](*args)
        except (NotImplementedError, AttributeError) as error:
            emit("native_shell_api", name, "capability_exception", request_id=request_id,
                 result="capability_unavailable", exception=error)
            return self._error("capability_unavailable", request_id, detail=str(error)[:160])
        except Exception as error:
            # Do not expose tracebacks or sensitive business data over the host API.
            emit("native_shell_api", name, "handler_exception", request_id=request_id,
                 result="internal_error", exception=error, include_stack=True)
            return self._error("internal_error", request_id)

    def invoke_async(self, name: str, args: list[Any] | None = None,
                     *, request_id: str | None = None) -> Future:
        request_id = str(request_id or uuid.uuid4().hex)
        if not self._slots.acquire(blocking=False):
            future: Future = Future()
            future.set_result(self._error("busy", request_id))
            return future
        with self._lock:
            if self._closed:
                self._slots.release()
                future = Future()
                future.set_result(self._error("host_closed", request_id))
                return future
        try:
            future = self._executor.submit(self.invoke, name, args, request_id=request_id)
        except Exception:
            self._slots.release()
            raise
        future.add_done_callback(lambda _done: self._slots.release())
        return future

    def subscribe(self, event_name: str, callback: Callable[[dict], None]) -> Callable[[], None]:
        if not isinstance(event_name, str) or not event_name or not callable(callback):
            raise ValueError("event_name and callback are required")
        token = uuid.uuid4().hex
        with self._lock:
            if self._closed:
                raise RuntimeError("host adapter is closed")
            self._subscribers.setdefault(event_name, {})[token] = callback
            if self._event_thread is None:
                self._event_stop.clear()
                self._event_thread = threading.Thread(target=self._pump_events,
                    name="weavien-host-events", daemon=True)
                self._event_thread.start()

        def unsubscribe() -> None:
            with self._lock:
                listeners = self._subscribers.get(event_name)
                if listeners:
                    listeners.pop(token, None)
                    if not listeners:
                        self._subscribers.pop(event_name, None)
                if not self._subscribers:
                    self._event_stop.set()
        return unsubscribe

    def _pump_events(self) -> None:
        # Compatibility with the existing pull-only event queue; bounded and
        # single-consumer. New Host-native event sources should publish directly.
        while not self._event_stop.is_set():
            result = self.invoke("poll_events", [])
            if isinstance(result, list):
                for event in result:
                    if not isinstance(event, dict):
                        continue
                    name = str(event.get("name") or "runtime.event")
                    with self._lock:
                        callbacks = tuple(self._subscribers.get(name, {}).values())
                        callbacks += tuple(self._subscribers.get("*", {}).values())
                    for callback in callbacks:
                        try:
                            callback(event)
                        except Exception:
                            continue
            self._event_stop.wait(0.12)
        with self._lock:
            self._event_thread = None

    @staticmethod
    def _reject_non_json(value):
        raise TypeError(f"non-JSON value: {type(value).__name__}")

    @staticmethod
    def _validate(name: str, args: list[Any]) -> None:
        # Structural checks at the transport edge. Domain validation remains in
        # the existing services; this list prevents malformed host payloads.
        object_positions = {
            "settings_set": {1}, "settings_update": {0}, "ai_config_update": {0},
            "ai_test_connection": {0}, "ai_template_save": {0},
            "workspace_operation": {2}, "ofes_action": {1},
            "capability_invoke": {1, 2},
        }
        for index in object_positions.get(name, ()):
            if index < len(args) and args[index] is not None and not isinstance(args[index], (dict, list, str, bool, int, float)):
                raise ValueError(f"argument {index + 1} must be JSON data")
        if name == "window_chrome" and args and args[0] not in {
            # Preserve the actual legacy window_chrome.js action vocabulary.
            # drag/resize-top are accepted for contract compatibility but the
            # WinForms host reports them unavailable because native chrome owns it.
            "enable", "state", "drag", "resize-top", "minimize", "maximize",
            "restore", "close", "toggle-maximize", "focus", "get-state",
            "set-title", "set-size",
        }:
            raise ValueError("unsupported window action")
        if name == "capability_invoke":
            if not args or not isinstance(args[0], str) or not args[0].strip():
                raise ValueError("operation_id is required")
            if len(args) > 1 and not isinstance(args[1], dict):
                raise ValueError("payload must be an object")
            if len(args) > 2 and args[2] is not None and not isinstance(args[2], list):
                raise ValueError("permissions must be an array")

    @staticmethod
    def _error(code: str, request_id: str, **extra) -> dict:
        # Keep the legacy top-level `ok`/`error` shape expected by the shell.
        return {"ok": False, "error": code, "request_id": request_id, **extra}

    def close(self, timeout: float = 2.0) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._subscribers.clear()
            self._event_stop.set()
            thread = self._event_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(max(0.0, min(float(timeout), 5.0)))
        self._executor.shutdown(wait=False, cancel_futures=True)

