"""Subprocess-backed OFES element endpoint using newline-delimited JSON messages.

The parent owns the public manifest and validates every request/response. The
child owns only its implementation. This is a local process boundary, not a
network protocol or a security sandbox.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import uuid
import queue
import secrets
from collections.abc import Mapping, Sequence
from typing import Any

from .contracts import (ElementHealth, ElementManifest, ElementRunState,
                        InvocationContext, validate_payload)


class ProcessElement:
    def __init__(self, manifest: ElementManifest, command: Sequence[str], *,
                 startup_timeout: float = 5.0, invocation_timeout: float = 10.0,
                 cwd: str | None = None, env: Mapping[str, str] | None = None,
                 require_fresh_handshake: bool = False):
        if not command:
            raise ValueError("process_command_required")
        for name, value in (("startup_timeout", startup_timeout),
                            ("invocation_timeout", invocation_timeout)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"invalid_{name}")
        self._manifest = manifest
        self._command = list(command)
        self._startup_timeout = startup_timeout
        self._invocation_timeout = invocation_timeout
        self._cwd = cwd
        self._require_fresh_handshake = bool(require_fresh_handshake)
        self._session_nonce: str | None = None
        # NDJSON is an explicit UTF-8 protocol. Windows child Python processes
        # otherwise inherit a locale code page for redirected stdout.
        self._env = dict(os.environ)
        if env is not None:
            self._env.update(env)
        self._env["PYTHONIOENCODING"] = "utf-8"
        self._env.pop("WEAVIEN_OFES_SESSION_NONCE", None)
        self._lock = threading.RLock()
        self._lines: queue.Queue[str | BaseException] = queue.Queue()
        self._process: subprocess.Popen | None = None
        self._health = ElementHealth.RECOVERING
        self._run_state = ElementRunState.IDLE
        self._accepting = False
        self._in_flight = 0
        self._last_error = ""
        self._last_exit_code: int | None = None
        self._completed_response_ids: set[str] = set()
        self._start()

    @property
    def manifest(self) -> ElementManifest:
        return self._manifest

    @property
    def is_alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def state(self) -> dict[str, Any]:
        process = self._process
        exit_code = process.poll() if process is not None else self._last_exit_code
        return {"element_id": self._manifest.id, "health": self._health.value,
                "run_state": self._run_state.value, "accepting": self._accepting,
                "in_flight": self._in_flight, "is_alive": self.is_alive,
                "last_error": self._last_error, "exit_code": exit_code,
                "session_id": self._session_nonce}

    def _start(self) -> None:
        self._lines = queue.Queue()
        if self._require_fresh_handshake:
            self._session_nonce = secrets.token_urlsafe(32)
            self._env["WEAVIEN_OFES_SESSION_NONCE"] = self._session_nonce
        else:
            self._session_nonce = None
            self._env.pop("WEAVIEN_OFES_SESSION_NONCE", None)
        self._health = ElementHealth.RECOVERING
        self._accepting = False
        process = subprocess.Popen(
            self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1,
            cwd=self._cwd, env=self._env,
        )
        self._process = process
        def pump_stdout():
            try:
                assert process.stdout is not None
                for line in process.stdout:
                    self._lines.put(line)
            except BaseException as exc:
                self._lines.put(exc)
            finally:
                self._lines.put("")  # EOF sentinel: fail fast instead of waiting for invocation timeout.
        threading.Thread(target=pump_stdout, daemon=True).start()
        try:
            line = self._readline(self._startup_timeout)
            hello = json.loads(line)
            if hello.get("type") != "ready" or hello.get("element_id") != self._manifest.id:
                raise RuntimeError("process_element_handshake_mismatch")
            if hello.get("version") != self._manifest.version:
                raise RuntimeError("process_element_version_mismatch")
            if self._require_fresh_handshake and not secrets.compare_digest(
                    str(hello.get("session_nonce", "")), self._session_nonce or ""):
                raise RuntimeError("process_element_fresh_handshake_failed")
            self._health = ElementHealth.NORMAL
            self._run_state = ElementRunState.IDLE
            self._accepting = True
            self._last_error = ""
        except Exception:
            self.close()
            raise

    def _readline(self, timeout: float) -> str:
        try:
            item = self._lines.get(timeout=timeout)
        except queue.Empty:
            self._health = ElementHealth.TIMED_OUT
            self._last_error = "process_element_timeout"
            self.close(preserve_health=True)
            raise TimeoutError("process_element_timeout")
        if isinstance(item, BaseException):
            raise RuntimeError("process_element_read_failed") from item
        if not item:
            process = self._process
            code = process.poll() if process is not None else self._last_exit_code
            if process is not None and code is None:
                try:
                    code = process.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    pass
            self._last_exit_code = code
            self._health = (ElementHealth.CRASHED if code not in (None, 0)
                            else ElementHealth.UNREACHABLE)
            self._last_error = f"process_element_exited:{code}"
            raise RuntimeError("process_element_exited")
        return item

    def invoke(self, operation_id: str, payload: Mapping[str, Any],
               context: InvocationContext | None = None) -> dict[str, Any]:
        context = context or InvocationContext()
        operation = self._manifest.operation(operation_id)
        missing = set(operation.permissions) - set(context.permissions)
        if missing:
            raise PermissionError(f"permission_required:{','.join(sorted(missing))}")
        validate_payload(payload, operation.inputs, "input")
        with self._lock:
            process = self._process
            if (not self._accepting or process is None or process.poll() is not None
                    or process.stdin is None):
                if process is not None and process.poll() not in (None, 0):
                    self._health = ElementHealth.CRASHED
                raise RuntimeError("process_element_unavailable")
            request_id = uuid.uuid4().hex
            message = {"type": "invoke", "id": request_id, "operation": operation_id,
                       "payload": dict(payload), "invocation_id": context.invocation_id}
            self._in_flight += 1
            self._run_state = ElementRunState.BUSY
            try:
                try:
                    process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
                    process.stdin.flush()
                    while True:
                        response = json.loads(self._readline(self._invocation_timeout))
                        response_id = response.get("id")
                        if response_id == request_id:
                            break
                        # A duplicated response for a completed request is harmless;
                        # an unknown response would corrupt request correlation.
                        if response_id in self._completed_response_ids:
                            continue
                        self.close(preserve_health=True)
                        self._health = ElementHealth.UNREACHABLE
                        raise RuntimeError("process_element_response_id_mismatch")
                except TimeoutError:
                    raise
                except (BrokenPipeError, OSError, json.JSONDecodeError) as exc:
                    self._health = ElementHealth.UNREACHABLE
                    self._last_error = "process_element_transport_failed"
                    self.close(preserve_health=True)
                    raise RuntimeError("process_element_transport_failed") from exc
                if not response.get("ok"):
                    raise RuntimeError(str(response.get("error") or "process_element_invocation_failed"))
                result = response.get("result")
                validate_payload(result, operation.outputs, "output")
                self._completed_response_ids.add(request_id)
                if len(self._completed_response_ids) > 1024:
                    self._completed_response_ids.clear()
                self._health = ElementHealth.NORMAL
                self._last_error = ""
                return dict(result)
            finally:
                self._in_flight -= 1
                if self._run_state != ElementRunState.STOPPED:
                    self._run_state = (ElementRunState.DRAINING if not self._accepting
                                       else ElementRunState.IDLE)

    def restart(self) -> None:
        """Provider-owned restart with a fresh identity/version handshake."""
        with self._lock:
            if self._in_flight:
                raise RuntimeError("process_element_restart_requires_drain")
            self.close()
            self._start()

    def begin_drain(self) -> None:
        with self._lock:
            self._accepting = False
            self._run_state = (ElementRunState.DRAINING if self._in_flight
                               else ElementRunState.IDLE)

    def close(self, *, preserve_health: bool = False) -> None:
        with self._lock:
            process, self._process = self._process, None
            self._accepting = False
            self._run_state = ElementRunState.STOPPED
            if process is None:
                return
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=1.0)
            # Avoid closing TextIOWrapper stdout while the pump thread may be
            # blocked in readline(); close can wait on its read lock. Terminating
            # the child closes the pipe and lets the daemon reader exit naturally.
            if process.stdin is not None:
                try:
                    process.stdin.close()
                except OSError:
                    pass
            self._last_exit_code = process.poll()
            if not preserve_health:
                # Explicit owner shutdown is not a crash even though terminate()
                # commonly yields a non-zero platform-specific return code.
                self._health = ElementHealth.NORMAL
