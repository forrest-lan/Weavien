"""Python-first execution of active OFES relation compositions.

The engine owns topology ordering and contract-checked data transfer. GUI layers
may display its composition description, but never decide execution semantics.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from threading import Event, RLock
from time import monotonic
from uuid import uuid4
from typing import Any, Mapping

from .contracts import ElementHealth, ElementRunState, InvocationContext, validate_payload
from .coordinator import LocalEndpointDirectory, RelationRecord, RelationState


@dataclass(frozen=True, slots=True)
class ElementExecution:
    element_id: str
    operation_id: str
    inputs: Mapping[str, Any]
    outputs: Mapping[str, Any]
    status: str = "completed"
    attempts: int = 1


@dataclass(frozen=True, slots=True)
class DataTransfer:
    relation_id: str
    source_element: str
    target_element: str
    fields: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class CompositionExecution:
    order: tuple[str, ...]
    executions: tuple[ElementExecution, ...]
    invocation_id: str = ""
    relation_revision: int = 0
    error: Mapping[str, Any] | None = None
    transfers: tuple[DataTransfer, ...] = ()
    composition_id: str = "default"
    status: str = "completed"
    started_at: str = ""
    finished_at: str = ""
    recoverable_node: str = ""

    @property
    def outputs(self) -> dict[str, dict[str, Any]]:
        return {item.element_id: dict(item.outputs) for item in self.executions}

    def to_dict(self) -> dict[str, Any]:
        return {
            "invocation_id": self.invocation_id,
            "relation_revision": self.relation_revision,
            "order": list(self.order),
            "executions": [{
                "element_id": item.element_id,
                "operation_id": item.operation_id,
                "inputs": dict(item.inputs),
                "outputs": dict(item.outputs),
                "status": item.status,
                "attempts": item.attempts,
            } for item in self.executions],
            "outputs": self.outputs,
            "error": dict(self.error) if self.error else None,
            "transfers": [{
                "relation_id": item.relation_id,
                "source_element": item.source_element,
                "target_element": item.target_element,
                "fields": dict(item.fields),
            } for item in self.transfers],
            "composition_id": self.composition_id,
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "recoverable_node": self.recoverable_node,
        }


class CompositionRunState(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    VERIFICATION_REQUIRED = "verification_required"


class CompositionExecutionError(RuntimeError):
    def __init__(self, message: str, execution: CompositionExecution):
        super().__init__(message)
        self.execution = execution


class CompositionEngine:
    """Derive a deterministic DAG from active relations and execute it locally."""

    def __init__(self, coordinator, endpoints: LocalEndpointDirectory):
        self.coordinator = coordinator
        self.endpoints = endpoints
        self._executions: dict[str, CompositionExecution] = {}
        self._cancellations: dict[str, Event] = {}
        self._lock = RLock()

    def execution(self, invocation_id: str) -> CompositionExecution:
        with self._lock:
            try:
                return self._executions[invocation_id]
            except KeyError as exc:
                raise KeyError(f"composition_execution_not_found:{invocation_id}") from exc

    def executions(self, composition_id: str | None = None) -> tuple[CompositionExecution, ...]:
        with self._lock:
            records = tuple(self._executions.values())
        if composition_id is not None:
            records = tuple(x for x in records if x.composition_id == composition_id)
        return tuple(sorted(records, key=lambda x: (x.started_at, x.invocation_id)))

    def running_execution_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(
                key for key, value in self._executions.items()
                if value.status == CompositionRunState.RUNNING.value))

    def cancel(self, invocation_id: str) -> bool:
        """Request cooperative cancellation at the next safe node boundary."""
        with self._lock:
            event = self._cancellations.get(invocation_id)
            if event is None:
                return False
            event.set()
            return True

    def active_relations(self, composition_id: str = "default") -> tuple[RelationRecord, ...]:
        if not composition_id:
            raise ValueError("composition_id_required")
        return tuple(
            r for r in self.coordinator.relations()
            if r.state == RelationState.ACTIVE
            and (r.spec.composition_id or "default") == composition_id
        )

    def topology(self, composition_id: str = "default") -> tuple[str, ...]:
        relations = self.active_relations(composition_id)
        nodes = {r.spec.source_element for r in relations} | {
            r.spec.target_element for r in relations
        }
        outgoing = {node: set() for node in nodes}
        indegree = {node: 0 for node in nodes}
        for relation in relations:
            source, target = relation.spec.source_element, relation.spec.target_element
            if target not in outgoing[source]:
                outgoing[source].add(target)
                indegree[target] += 1
        ready = sorted(node for node, degree in indegree.items() if degree == 0)
        order = []
        while ready:
            node = ready.pop(0)
            order.append(node)
            for target in sorted(outgoing[node]):
                indegree[target] -= 1
                if indegree[target] == 0:
                    ready.append(target)
                    ready.sort()
        if len(order) != len(nodes):
            raise ValueError("active_relation_cycle_detected")
        return tuple(order)

    def execute(self, operation_by_element: Mapping[str, str],
                initial_inputs: Mapping[str, Mapping[str, Any]], *,
                context: InvocationContext | None = None,
                composition_id: str | None = None,
                timeout: float | None = None,
                max_retries: int = 0,
                progress=None) -> CompositionExecution:
        """Execute all active nodes in topological order.

        `initial_inputs` supplies inputs for source nodes (and may provide
        explicit values for otherwise-unmapped optional workflow inputs).
        Relation field_map entries are (target_input, source_output).
        """
        context = context or InvocationContext()
        if timeout is not None and (isinstance(timeout, bool) or
                not isinstance(timeout, (int, float)) or timeout <= 0):
            raise ValueError("invalid_composition_timeout")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("invalid_composition_max_retries")
        selected_composition = composition_id or context.composition_id or "default"
        if context.composition_id and composition_id and context.composition_id != composition_id:
            raise ValueError("composition_context_mismatch")
        relations = self.active_relations(selected_composition)
        order = self.topology(selected_composition)
        if not order:
            raise ValueError(f"composition_has_no_active_relations:{selected_composition}")
        invocation_id = context.invocation_id or uuid4().hex
        started_at = datetime.now(timezone.utc).isoformat()
        deadline = monotonic() + timeout if timeout is not None else context.deadline
        if not context.invocation_id:
            context = InvocationContext(
                context.permissions, invocation_id, context.relation_id,
                context.composition_id, deadline)
        elif deadline and context.deadline != deadline:
            context = InvocationContext(context.permissions, context.invocation_id,
                                        context.relation_id, context.composition_id, deadline)
        cancellation = Event()
        running = CompositionExecution(
            order, (), invocation_id, self.coordinator.revision, None, (),
            selected_composition, CompositionRunState.RUNNING.value, started_at)
        with self._lock:
            if invocation_id in self._cancellations:
                raise ValueError(f"duplicate_composition_invocation:{invocation_id}")
            self._cancellations[invocation_id] = cancellation
            self._executions[invocation_id] = running
        acquired = []
        try:
            for relation in relations:
                self.coordinator.begin_invocation(relation.id)
                acquired.append(relation.id)
            result = self._execute_active(
                relations, order, operation_by_element, initial_inputs, context,
                invocation_id, selected_composition, cancellation, deadline,
                max_retries, started_at, progress)
            with self._lock:
                self._executions[invocation_id] = result
            return result
        except CompositionExecutionError as exc:
            with self._lock:
                self._executions[invocation_id] = exc.execution
            raise
        except Exception as exc:
            failed = CompositionExecution(
                order, (), invocation_id, self.coordinator.revision,
                {"element_id": "", "operation_id": "",
                 "error_type": type(exc).__name__, "message": str(exc)}, (),
                selected_composition, CompositionRunState.FAILED.value,
                started_at, datetime.now(timezone.utc).isoformat())
            with self._lock:
                self._executions[invocation_id] = failed
            raise
        finally:
            for relation_id in reversed(acquired):
                self.coordinator.end_invocation(relation_id)
            with self._lock:
                self._cancellations.pop(invocation_id, None)

    def _execute_active(self, relations, order, operation_by_element,
                        initial_inputs, context, invocation_id,
                        composition_id, cancellation, deadline, max_retries,
                        started_at, progress=None) -> CompositionExecution:
        executions: list[ElementExecution] = []
        transfers: list[DataTransfer] = []
        output_by_element: dict[str, dict[str, Any]] = {}
        incoming: dict[str, list[RelationRecord]] = {node: [] for node in order}
        for relation in relations:
            incoming[relation.spec.target_element].append(relation)

        for element_id in order:
            boundary_error = None
            boundary_status = None
            if cancellation.is_set():
                boundary_error, boundary_status = "composition_cancelled", CompositionRunState.CANCELLED
            elif deadline and monotonic() >= deadline:
                boundary_error, boundary_status = "composition_timed_out", CompositionRunState.TIMED_OUT
            if boundary_error:
                error = {"element_id": element_id, "operation_id": "",
                         "error_type": boundary_status.value, "message": boundary_error}
                partial = CompositionExecution(
                    order, tuple(executions), invocation_id, self.coordinator.revision,
                    error, tuple(transfers), composition_id, boundary_status.value,
                    started_at, datetime.now(timezone.utc).isoformat(), element_id)
                raise CompositionExecutionError(boundary_error, partial)
            operation_id = operation_by_element.get(element_id)
            if not operation_id:
                raise ValueError(f"operation_not_selected:{element_id}")
            manifest = self.coordinator.manifest(element_id)
            contract = manifest.operation(operation_id)
            payload = dict(initial_inputs.get(element_id, {}))
            for relation in sorted(incoming[element_id], key=lambda r: r.id):
                source_id = relation.spec.source_element
                if source_id not in output_by_element:
                    raise ValueError(f"upstream_not_executed:{source_id}")
                source_outputs = output_by_element[source_id]
                transferred = {}
                for target_field, source_field in relation.spec.field_map:
                    if source_field not in source_outputs:
                        raise ValueError(f"relation_output_missing:{source_id}:{source_field}")
                    value = source_outputs[source_field]
                    if target_field in payload and payload[target_field] != value:
                        raise ValueError(f"relation_input_conflict:{element_id}:{target_field}")
                    payload[target_field] = value
                    transferred[target_field] = value
                transfers.append(DataTransfer(relation.id, source_id, element_id, transferred))

            # Preflight makes composition failures explicit; the endpoint remains
            # authoritative and validates again at its trust boundary.
            validate_payload(payload, contract.inputs, "input")
            # A caller-supplied permission set is not an authorization grant.
            # The endpoint receives only permissions explicitly granted on
            # active relations belonging to this composition.
            relation_grants = set()
            for relation in relations:
                is_selected_source = (
                    relation.spec.source_element == element_id
                    and relation.spec.source_operation == operation_id
                )
                is_selected_target = (
                    relation.spec.target_element == element_id
                    and relation.spec.target_operation == operation_id
                )
                if is_selected_source or is_selected_target:
                    relation_grants.update(relation.granted_permissions)
            element_context = InvocationContext(
                permissions=frozenset(relation_grants),
                invocation_id=invocation_id,
                relation_id="",
                composition_id=composition_id,
                deadline=deadline or 0.0,
            )
            attempts = 0
            retry_allowed = not contract.side_effects or contract.idempotent
            last_exc: Exception | None = None
            if callable(progress):
                progress({"element_id": element_id, "operation_id": operation_id,
                          "status": "running", "attempts": 0})
            while True:
                attempts += 1
                try:
                    result = self.endpoints.invoke(
                        element_id, operation_id, payload, element_context)
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    if attempts <= max_retries and retry_allowed and not cancellation.is_set() \
                            and not (deadline and monotonic() >= deadline):
                        continue
                    break
            if last_exc is not None:
                exc = last_exc
                if callable(progress):
                    progress({"element_id": element_id, "operation_id": operation_id,
                              "status": "failed", "attempts": attempts,
                              "error": str(exc)})
                error = {
                    "element_id": element_id,
                    "operation_id": operation_id,
                    "error_type": type(exc).__name__,
                    "message": str(exc),
                    "attempts": attempts,
                    "retry_allowed": retry_allowed,
                }
                uncertain_side_effect = (
                    isinstance(exc, TimeoutError) and contract.side_effects
                    and not contract.idempotent)
                status = (CompositionRunState.VERIFICATION_REQUIRED
                          if uncertain_side_effect else
                          CompositionRunState.TIMED_OUT if isinstance(exc, TimeoutError)
                          else CompositionRunState.FAILED)
                if uncertain_side_effect:
                    error["side_effect_state"] = "unknown_requires_provider_verification"
                message = str(exc)
                if isinstance(exc, TimeoutError):
                    health = ElementHealth.TIMED_OUT
                elif "exited" in message or "crash" in message:
                    health = ElementHealth.CRASHED
                elif "unavailable" in message or "transport" in message:
                    health = ElementHealth.UNREACHABLE
                else:
                    health = ElementHealth.DEGRADED
                try:
                    self.coordinator.report_element_status(
                        element_id, health=health, run_state=ElementRunState.IDLE,
                        accepting=health == ElementHealth.DEGRADED, reason=message)
                except (AttributeError, KeyError, ValueError):
                    pass
                partial = CompositionExecution(
                    order, tuple(executions), invocation_id,
                    self.coordinator.revision, error, tuple(transfers),
                    composition_id, status.value, started_at,
                    datetime.now(timezone.utc).isoformat(),
                    element_id if retry_allowed else "")
                raise CompositionExecutionError(
                    f"composition_execution_failed:{element_id}:{operation_id}", partial
                ) from exc
            output_by_element[element_id] = result
            executions.append(ElementExecution(
                element_id, operation_id, payload, result, attempts=attempts))
            if callable(progress):
                progress({"element_id": element_id, "operation_id": operation_id,
                          "status": "completed", "attempts": attempts})
            with self._lock:
                self._executions[invocation_id] = CompositionExecution(
                    order, tuple(executions), invocation_id,
                    self.coordinator.revision, None, tuple(transfers),
                    composition_id, CompositionRunState.RUNNING.value, started_at)

        return CompositionExecution(
            order, tuple(executions), invocation_id, self.coordinator.revision,
            None, tuple(transfers), composition_id, CompositionRunState.COMPLETED.value,
            started_at, datetime.now(timezone.utc).isoformat())
