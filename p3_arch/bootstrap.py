"""Single-use Runtime lifecycle with explicit states and bounded cleanup."""
from __future__ import annotations

from enum import Enum
import threading
import traceback


class RuntimeState(str, Enum):
    CREATED = "CREATED"
    INITIALIZING = "INITIALIZING"
    READY = "READY"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


_ALLOWED = {
    RuntimeState.CREATED: {RuntimeState.INITIALIZING, RuntimeState.STOPPING},
    RuntimeState.INITIALIZING: {RuntimeState.READY, RuntimeState.STOPPING, RuntimeState.FAILED},
    RuntimeState.READY: {RuntimeState.RUNNING, RuntimeState.STOPPING, RuntimeState.FAILED},
    RuntimeState.RUNNING: {RuntimeState.STOPPING, RuntimeState.FAILED},
    RuntimeState.STOPPING: {RuntimeState.STOPPED, RuntimeState.FAILED},
    RuntimeState.STOPPED: set(),
    RuntimeState.FAILED: {RuntimeState.STOPPING},
}


class RuntimeBootstrap:
    """Own service startup, host execution, failure propagation and shutdown.

    A RuntimeBootstrap instance is intentionally single-use. Composition is
    injected before ``run``; a second invocation is an explicit state error.
    """

    def __init__(self, *, services=(), host=None, on_error=None):
        self.services = list(services)
        self.host = host
        self.on_error = on_error or (lambda error: traceback.print_exception(error))
        self._started = []
        self._state = RuntimeState.CREATED
        self._lock = threading.RLock()
        self._cleanup_started = False
        self._failure = None

    @property
    def state(self):
        with self._lock:
            return self._state

    @property
    def failure(self):
        return self._failure

    def _transition(self, target):
        target = RuntimeState(target)
        with self._lock:
            if target not in _ALLOWED[self._state]:
                raise RuntimeError(f"illegal Runtime state transition: {self._state.value} -> {target.value}")
            self._state = target

    def add_service(self, service):
        with self._lock:
            if self._state is not RuntimeState.CREATED:
                raise RuntimeError("services must be registered before startup")
            self.services.append(service)

    def start(self):
        self._transition(RuntimeState.INITIALIZING)
        try:
            for service in self.services:
                start = getattr(service, "start", None)
                if start:
                    start()
                self._started.append(service)
            self._transition(RuntimeState.READY)
            return self
        except Exception as error:
            self._failure = error
            self._transition(RuntimeState.FAILED)
            self._report(error)
            self.close()
            raise

    def run(self):
        if self.state is not RuntimeState.CREATED:
            raise RuntimeError(f"Runtime can only run once from CREATED; current state is {self.state.value}")
        self.start()
        try:
            if self.state is RuntimeState.FAILED:
                raise self._failure or RuntimeError("Runtime failed during initialization")
            self._transition(RuntimeState.RUNNING)
            if self.host is None:
                raise RuntimeError("GUI Host has not been configured")
            self.host.run()
        except Exception as error:
            should_report = False
            with self._lock:
                if self._state is not RuntimeState.FAILED:
                    self._failure = error
                    should_report = True
                if self._state in (RuntimeState.READY, RuntimeState.RUNNING, RuntimeState.STOPPING):
                    self._state = RuntimeState.FAILED
            if should_report:
                self._report(error)
            raise
        finally:
            self.close()

    def service_failed(self, service_name, detail):
        """Handle unexpected child/service exit without waiting for GUI return."""
        if self.state not in (RuntimeState.READY, RuntimeState.RUNNING):
            return False
        error = RuntimeError(f"runtime service exited unexpectedly: {service_name}: {detail}")
        self._failure = error
        with self._lock:
            if self._state in (RuntimeState.READY, RuntimeState.RUNNING):
                self._state = RuntimeState.FAILED
        self._report(error)
        request_close = getattr(self.host, "request_close", None)
        if callable(request_close):
            try:
                request_close()
            except Exception as close_error:
                self._report(close_error)
        else:
            self.close()
        return True

    def request_stop(self):
        state = self.state
        if state in (RuntimeState.STOPPED, RuntimeState.FAILED, RuntimeState.STOPPING):
            return
        if state is RuntimeState.CREATED:
            self._transition(RuntimeState.STOPPING)
            self.close()
            return
        self._transition(RuntimeState.STOPPING)
        request_close = getattr(self.host, "request_close", None)
        if callable(request_close):
            request_close()
        else:
            self.close()

    def _report(self, error):
        try:
            self.on_error(error)
        except Exception:
            traceback.print_exc()

    def close(self):
        with self._lock:
            if self._cleanup_started or self._state is RuntimeState.STOPPED:
                return
            self._cleanup_started = True
            was_failed = self._state is RuntimeState.FAILED
            if self._state is not RuntimeState.STOPPING and not was_failed:
                if RuntimeState.STOPPING not in _ALLOWED[self._state]:
                    raise RuntimeError(f"cannot close Runtime from {self._state.value}")
                self._state = RuntimeState.STOPPING
        cleanup_errors = []
        try:
            if self.host is not None:
                try:
                    self.host.close()
                except Exception as error:
                    cleanup_errors.append(error)
            for service in reversed(self._started):
                close = getattr(service, "close", None) or getattr(service, "dispose", None)
                if close:
                    try:
                        close()
                    except Exception as error:
                        cleanup_errors.append(error)
            self._started.clear()
        finally:
            with self._lock:
                if cleanup_errors and self._failure is None:
                    self._failure = cleanup_errors[0]
                    self._state = RuntimeState.FAILED
                elif self._state is RuntimeState.STOPPING:
                    self._state = RuntimeState.STOPPED
            for error in cleanup_errors:
                self._report(error)
