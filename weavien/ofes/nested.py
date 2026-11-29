"""A composition exposed as one functional element without copying its members."""
from __future__ import annotations

from typing import Any, Mapping
from threading import RLock

from .composition_engine import CompositionEngine
from .contracts import ElementManifest, InvocationContext, OperationContract
from .element import FunctionalElement


class NestedCompositionElement(FunctionalElement):
    """Adapter over an existing engine; internal elements and relations stay intact."""

    def __init__(self, element_id: str, name: str, engine: CompositionEngine,
                 operation_by_element: Mapping[str, str],
                 input_bindings: Mapping[str, tuple[str, str]],
                 output_bindings: Mapping[str, tuple[str, str]], *,
                 operation_id: str = "composition.run", version: str = "1.0.0",
                 permissions: tuple[str, ...] = ()):
        if not input_bindings or not output_bindings:
            raise ValueError("nested_composition_interfaces_required")
        self.engine = engine
        self.operation_by_element = dict(operation_by_element)
        self.input_bindings = dict(input_bindings)
        self.output_bindings = dict(output_bindings)
        self._invoke_lock = RLock()
        self._validate_bindings()
        inputs = {
            external: engine.coordinator.manifest(member).operation(
                self.operation_by_element[member]
            ).inputs[field]
            for external, (member, field) in self.input_bindings.items()
        }
        outputs = {
            external: engine.coordinator.manifest(member).operation(
                self.operation_by_element[member]
            ).outputs[field]
            for external, (member, field) in self.output_bindings.items()
        }
        manifest = ElementManifest(
            element_id, version, name,
            (OperationContract(operation_id, inputs, outputs, permissions),),
            capabilities=("nested-composition", operation_id),
        )
        self.operation_id = operation_id
        super().__init__(manifest, {operation_id: self._run})

    def _validate_bindings(self) -> None:
        topology = set(self.engine.topology())
        if not topology:
            raise ValueError("nested_composition_has_no_active_relations")
        for member in topology:
            if member not in self.operation_by_element:
                raise ValueError(f"nested_composition_operation_missing:{member}")
        for external, (member, field) in self.input_bindings.items():
            contract = self.engine.coordinator.manifest(member).operation(
                self.operation_by_element[member]
            )
            if not external or field not in contract.inputs:
                raise ValueError(f"nested_composition_input_invalid:{external}")
        for external, (member, field) in self.output_bindings.items():
            contract = self.engine.coordinator.manifest(member).operation(
                self.operation_by_element[member]
            )
            if not external or field not in contract.outputs:
                raise ValueError(f"nested_composition_output_invalid:{external}")

    def _run(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        initial: dict[str, dict[str, Any]] = {}
        for external, (member, field) in self.input_bindings.items():
            initial.setdefault(member, {})[field] = payload[external]
        execution = self.engine.execute(self.operation_by_element, initial,
                                        context=self._nested_context)
        self.last_execution = execution
        return {
            external: execution.outputs[member][field]
            for external, (member, field) in self.output_bindings.items()
        }

    def invoke(self, operation_id: str, payload: Mapping[str, Any],
               context: InvocationContext | None = None) -> dict[str, Any]:
        with self._invoke_lock:
            self._nested_context = context or InvocationContext()
            try:
                return super().invoke(operation_id, payload, context)
            finally:
                self._nested_context = InvocationContext()

    def describe(self) -> dict[str, Any]:
        relations = self.engine.active_relations()
        return {
            "id": self.manifest.id,
            "kind": "nested-composition",
            "members": list(self.engine.topology()),
            "relations": [relation.id for relation in relations],
            "inputs": dict(self.manifest.operation(self.operation_id).inputs),
            "outputs": dict(self.manifest.operation(self.operation_id).outputs),
        }
