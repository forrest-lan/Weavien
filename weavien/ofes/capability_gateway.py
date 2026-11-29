"""Unified, auditable entry point for native and composed capabilities.

The gateway is deliberately thin: service ownership stays with the existing
adapters, and composed execution stays with OFES.  It adds no registry,
coordinator, permission store, or business implementation.
"""
from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any, Callable, Mapping

from .contracts import InvocationContext
from .intent import CompositionPlan, IntentRequest


class CapabilityGateway:
    def __init__(self, runtime, *, event_sink: Callable[[str, dict], None] | None = None):
        self.runtime = runtime
        self._event_sink = event_sink

    def _emit(self, kind: str, *, correlation_id: str, **payload) -> None:
        if self._event_sink is None:
            return
        self._event_sink("ofes:event", {
            "source": "capability-gateway",
            "type": kind,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "correlationId": correlation_id,
            **payload,
        })

    def discover(self) -> list[dict[str, Any]]:
        result = []
        for element_id in sorted(self.runtime.registry.element_ids):
            element = self.runtime.registry.get(element_id)
            manifest = element.manifest
            state = element.state
            result.append({
                "elementId": manifest.id,
                "name": manifest.name,
                "version": manifest.version,
                "ownership": manifest.ownership,
                "lifecycle": state["lifecycle"],
                "health": state["health"],
                "operations": [{
                    "id": operation.id,
                    "inputs": dict(operation.inputs),
                    "outputs": dict(operation.outputs),
                    "permissions": list(operation.permissions),
                    "sideEffects": operation.side_effects,
                } for operation in manifest.operations],
            })
        return result

    def direct(self, operation_id: str, payload: Mapping[str, Any], *,
               permissions: tuple[str, ...] = (), actor: str = "weavien-native",
               correlation_id: str | None = None) -> dict[str, Any]:
        """Mode A: invoke the one existing adapter/service without Composition."""
        correlation_id = correlation_id or uuid.uuid4().hex
        matches = [self.runtime.registry.get(key) for key in self.runtime.registry.element_ids
                   if any(op.id == operation_id
                          for op in self.runtime.registry.get(key).manifest.operations)]
        if not matches:
            raise KeyError(f"capability_not_found:{operation_id}")
        if len(matches) != 1:
            raise ValueError(f"capability_ambiguous:{operation_id}")
        element = matches[0]
        self._emit("operation.started", correlation_id=correlation_id,
                   elementId=element.manifest.id, operationId=operation_id, actor=actor)
        try:
            result = element.invoke(operation_id, payload, InvocationContext(
                permissions=frozenset(permissions), invocation_id=correlation_id))
        except Exception as exc:
            self._emit("operation.failed", correlation_id=correlation_id,
                       elementId=element.manifest.id, operationId=operation_id,
                       error=str(exc))
            raise
        self._emit("operation.completed", correlation_id=correlation_id,
                   elementId=element.manifest.id, operationId=operation_id)
        return result

    def propose(self, goal: str, *, inputs: Mapping[str, str], outputs: Mapping[str, str],
                required_capabilities: tuple[str, ...] = ()) -> dict[str, Any]:
        """Mode B planning.  No relation or grant is created here."""
        plan = self.runtime.intent.propose(IntentRequest(
            goal, dict(inputs), dict(outputs), required_capabilities))
        return self.describe_plan(plan)

    @staticmethod
    def describe_plan(plan: CompositionPlan) -> dict[str, Any]:
        return {
            "id": plan.id,
            "goal": plan.goal,
            "inputs": dict(plan.inputs),
            "outputs": dict(plan.outputs),
            "requiredPermissions": list(plan.required_permissions),
            "validated": plan.validated,
            "steps": [{
                "elementId": step.element_id,
                "operationId": step.operation_id,
                "bindings": [list(binding) for binding in step.bindings],
            } for step in plan.steps],
        }

    def activate(self, plan: CompositionPlan, *, authorized_by: str,
                 permissions: tuple[str, ...]) -> Any:
        """Create/authorize relations only after an explicit caller decision."""
        correlation_id = plan.id
        self._emit("composition.authorization_requested", correlation_id=correlation_id,
                   permissions=list(plan.required_permissions))
        composition = self.runtime.intent.activate(
            plan, authorized_by=authorized_by, permissions=permissions)
        self._emit("composition.activated", correlation_id=correlation_id,
                   authorizedBy=authorized_by)
        return composition

