"""Composable workflows built from independent elements and explicit relations."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .contracts import InvocationContext
from .registry import ElementRegistry, Relation


@dataclass(frozen=True, slots=True)
class CompositionStep:
    element_id: str
    operation_id: str
    # target input field -> ("input" | "previous", source field)
    bindings: tuple[tuple[str, str, str], ...]


class Composition:
    """A new externally callable unit; member elements remain independently registered."""
    def __init__(self, composition_id: str, name: str, registry: ElementRegistry,
                 input_schema: Mapping[str, str], steps: tuple[CompositionStep, ...],
                 output_schema: Mapping[str, str], *, coordinator=None, endpoints=None):
        if not composition_id or not steps:
            raise ValueError("composition_id_and_steps_required")
        self.id, self.name, self._registry = composition_id, name, registry
        self.input_schema, self.steps, self.output_schema = dict(input_schema), tuple(steps), dict(output_schema)
        self._coordinator, self._endpoints = coordinator, endpoints
        self._relation_ids: list[str] = []
        self._relations: list[Relation] = []
        self.last_trace = {}
        previous_outputs = None
        available_outputs: dict[str, Mapping[str, str]] = {}
        for index, step in enumerate(self.steps):
            element = registry.get(step.element_id)
            operation = element.manifest.operation(step.operation_id)
            bindings = {target: (source_kind, source_field)
                        for target, source_kind, source_field in step.bindings}
            if len(bindings) != len(step.bindings) or set(bindings) != set(operation.inputs):
                raise ValueError(f"composition_step_bindings_invalid:{index}")
            for target_field, (source_kind, source_field) in bindings.items():
                if source_kind == "input":
                    source_schema = self.input_schema
                elif source_kind == "previous":
                    source_schema = previous_outputs
                elif source_kind.startswith("step:"):
                    try:
                        source_index = int(source_kind.split(":", 1)[1])
                        source_schema = available_outputs[source_index]
                    except (ValueError, KeyError):
                        source_schema = None
                else:
                    source_schema = None
                if source_schema is None or source_field not in source_schema:
                    raise ValueError(f"composition_binding_source_missing:{index}:{source_field}")
                expected = operation.inputs[target_field]
                actual = source_schema[source_field]
                if actual != expected and "any" not in (actual, expected):
                    raise TypeError(f"composition_binding_type_mismatch:{index}:{source_field}")
            if index:
                prior = self.steps[index - 1]
                relation_fields = tuple((target, source) for target, kind, source in step.bindings
                                         if kind == "previous")
                if relation_fields:
                    relation = Relation(prior.element_id, prior.operation_id,
                                        step.element_id, step.operation_id, relation_fields)
                    registry.relate(relation)
                    self._relations.append(relation)
            previous_outputs = operation.outputs
            available_outputs[index] = operation.outputs
        if previous_outputs is None or dict(previous_outputs) != self.output_schema:
            raise ValueError("composition_output_schema_mismatch")

    def bind_relation_ids(self, relation_ids) -> None:
        self._relation_ids = list(relation_ids)

    def invoke(self, payload: Mapping[str, Any], context: InvocationContext | None = None) -> dict[str, Any]:
        from .contracts import validate_payload
        from uuid import uuid4
        context = context or InvocationContext()
        validate_payload(payload, self.input_schema, "input")
        if self._coordinator is not None:
            active = {r.id for r in self._coordinator.relations() if r.state.value == "active"}
            missing = set(self._relation_ids) - active
            if missing:
                raise RuntimeError("composition_relation_inactive:" + ",".join(sorted(missing)))
        acquired_relations = []
        try:
            if self._coordinator is not None:
                for relation_id in self._relation_ids:
                    self._coordinator.begin_invocation(relation_id)
                    acquired_relations.append(relation_id)
            return self._invoke_steps(payload, context)
        finally:
            if self._coordinator is not None:
                for relation_id in reversed(acquired_relations):
                    self._coordinator.end_invocation(relation_id)

    def _invoke_steps(self, payload: Mapping[str, Any], context: InvocationContext) -> dict[str, Any]:
        from uuid import uuid4
        previous: dict[str, Any] = {}
        trace = {"composition_id": self.id, "invocation_id": context.invocation_id or uuid4().hex,
                 "completed_steps": [], "failed_step": None}
        for index, step in enumerate(self.steps):
            arguments = {}
            for target, source_kind, source_field in step.bindings:
                if source_kind == "input":
                    source = payload
                elif source_kind == "previous":
                    source = previous
                elif source_kind.startswith("step:"):
                    source = trace.setdefault("step_outputs", {}).get(int(source_kind.split(":", 1)[1]), {})
                else:
                    raise ValueError(f"composition_binding_source_invalid:{source_kind}")
                arguments[target] = source[source_field]
            try:
                if self._endpoints is not None:
                    previous = self._endpoints.invoke(step.element_id, step.operation_id, arguments, context)
                else:
                    previous = self._registry.get(step.element_id).invoke(step.operation_id, arguments, context)
                trace["completed_steps"].append({"index": index, "element_id": step.element_id,
                                                  "operation_id": step.operation_id})
                trace.setdefault("step_outputs", {})[index] = previous
            except Exception as exc:
                trace["failed_step"] = {"index": index, "element_id": step.element_id,
                                        "operation_id": step.operation_id,
                                        "error_type": type(exc).__name__, "error": str(exc)}
                try:
                    exc.execution_trace = trace
                    exc.composition_step = index
                except Exception:
                    pass
                raise
        self.last_trace = trace
        return previous

    def dissolve(self) -> None:
        """Remove this composition's relationships without disposing member elements."""
        for relation in self._relations:
            self._registry.remove_relation(relation)
        self._relations.clear()

    def describe(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "members": [step.element_id for step in self.steps],
            "relations": [
                {"from": f"{item.source_element}.{item.source_operation}",
                 "to": f"{item.target_element}.{item.target_operation}"}
                for item in self._relations
            ],
            "inputs": dict(self.input_schema),
            "outputs": dict(self.output_schema),
        }
