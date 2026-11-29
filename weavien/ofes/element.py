"""An externally addressable functional element with a private implementation."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import nullcontext
from threading import Condition, RLock
from typing import Any

from .contracts import (ElementHealth, ElementLifecycle, ElementManifest,
                        ElementRunState, InvocationContext, validate_payload)


class FunctionalElement:
    def __init__(self, manifest: ElementManifest, handlers: Mapping[str, Callable], *,
                 availability_probe: Callable[[], Mapping[str, Any]] | None = None,
                 provider: Mapping[str, Any] | None = None):
        expected = {operation.id for operation in manifest.operations}
        if set(handlers) != expected:
            raise ValueError("handler_operations_must_match_manifest")
        if any(not callable(handler) for handler in handlers.values()):
            raise TypeError("element handlers must be callable")
        self._manifest = manifest
        self.__handlers = dict(handlers)
        self._lifecycle = ElementLifecycle.ACTIVE
        self._last_error = ""
        self._invocation_count = 0
        self._in_flight = 0
        self._accepting = True
        self._health = ElementHealth.NORMAL
        self._run_state = ElementRunState.IDLE
        self._availability_probe = availability_probe
        self._provider = dict(provider or {})
        # One element object is shared by every composition.  Stateful or
        # side-effecting operations are serialized without creating a second
        # service/editor instance.
        self._invoke_lock = RLock()
        self._state_lock = RLock()
        self._drained = Condition(self._state_lock)

    @property
    def manifest(self) -> ElementManifest:
        return self._manifest

    def invoke(self, operation_id: str, payload: Mapping[str, Any],
               context: InvocationContext | None = None) -> dict[str, Any]:
        if self._lifecycle != ElementLifecycle.ACTIVE:
            raise RuntimeError(f"element_not_active:{self._manifest.id}:{self._lifecycle.value}")
        availability = self.availability
        if not availability["available"]:
            raise RuntimeError(f"element_unavailable:{self._manifest.id}:{availability.get('reason') or 'resource_unavailable'}")
        context = context or InvocationContext()
        contract = self._manifest.operation(operation_id)
        required_permissions = set(self._manifest.permissions) | set(contract.permissions)
        missing_permissions = required_permissions - set(context.permissions)
        if missing_permissions:
            raise PermissionError(f"permission_required:{','.join(sorted(missing_permissions))}")
        validate_payload(payload, contract.inputs, "input")
        with self._state_lock:
            if not self._accepting:
                raise RuntimeError(f"element_not_accepting:{self._manifest.id}")
            self._in_flight += 1
            self._run_state = ElementRunState.BUSY
        guard = (self._invoke_lock if self._manifest.concurrency != "shared" or contract.side_effects
                 else nullcontext())
        try:
            with guard:
                result = self.__handlers[operation_id](dict(payload))
                validate_payload(result, contract.outputs, "output")
                self._invocation_count += 1
                self._last_error = ""
                self._health = ElementHealth.NORMAL
                return dict(result)
        except Exception as exc:
            self._last_error = str(exc)
            self._health = ElementHealth.DEGRADED
            raise
        finally:
            with self._state_lock:
                self._in_flight -= 1
                self._run_state = (ElementRunState.DRAINING if not self._accepting
                                   and self._in_flight else ElementRunState.IDLE)
                if self._in_flight == 0:
                    self._drained.notify_all()

    def pause(self) -> None:
        if self._lifecycle != ElementLifecycle.ACTIVE:
            raise RuntimeError(f"element_cannot_pause:{self._lifecycle.value}")
        self._lifecycle = ElementLifecycle.PAUSED

    def resume(self) -> None:
        if self._lifecycle != ElementLifecycle.PAUSED:
            raise RuntimeError(f"element_cannot_resume:{self._lifecycle.value}")
        self._lifecycle = ElementLifecycle.ACTIVE
        with self._state_lock:
            self._accepting = True
            self._run_state = ElementRunState.IDLE
            self._health = ElementHealth.NORMAL

    def stop(self) -> None:
        self._lifecycle = ElementLifecycle.STOPPED
        with self._state_lock:
            self._accepting = False
            self._run_state = ElementRunState.STOPPED

    def begin_drain(self) -> None:
        """Reject new calls while already-entered calls finish."""
        with self._state_lock:
            self._accepting = False
            self._run_state = (ElementRunState.DRAINING if self._in_flight
                               else ElementRunState.IDLE)

    def wait_drained(self, timeout: float | None = None) -> bool:
        with self._state_lock:
            return self._drained.wait_for(lambda: self._in_flight == 0, timeout)

    def begin_recovery(self) -> None:
        with self._state_lock:
            self._accepting = False
            self._health = ElementHealth.RECOVERING

    def complete_recovery(self) -> None:
        with self._state_lock:
            if self._in_flight:
                raise RuntimeError("element_recovery_requires_drain")
            self._health = ElementHealth.NORMAL
            self._accepting = True
            self._run_state = ElementRunState.IDLE

    @property
    def availability(self) -> dict[str, Any]:
        if self._availability_probe is None:
            return {"available": True, "state": "ready", "reason": ""}
        try:
            result = dict(self._availability_probe())
            result["available"] = result.get("available") is True
            result.setdefault("state", "ready" if result["available"] else "unavailable")
            result.setdefault("reason", "")
            return result
        except Exception as exc:
            return {"available": False, "state": "error", "reason": str(exc)}

    @property
    def state(self) -> dict[str, Any]:
        return {
            "lifecycle": self._lifecycle.value,
            "health": self._health.value,
            "run_state": self._run_state.value,
            "accepting": self._accepting,
            "in_flight": self._in_flight,
            "invocation_count": self._invocation_count,
            "last_error": self._last_error,
            "availability": self.availability,
            "provider": dict(self._provider),
            "ownership": self._manifest.ownership,
            "dependencies": list(self._manifest.dependencies),
            "concurrency": self._manifest.concurrency,
            "primitive_type": self._manifest.primitive_type,
            "resources": [{
                "id": item.id, "kind": item.kind, "required": item.required,
                "description": item.description,
            } for item in self._manifest.resources],
        }
