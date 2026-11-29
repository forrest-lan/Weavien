"""Deterministic intent-to-composition foundation.

This module does not pretend to understand arbitrary language.  It converts a
goal plus explicit I/O contracts into a verifiable plan; an AI element may
propose the contracts, but the OFES runtime independently validates them.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import re
from typing import Mapping

from .composition import Composition, CompositionStep
from .coordinator import RelationSpec


def _compatible(actual: str, expected: str) -> bool:
    return actual == expected or "any" in (actual, expected)


@dataclass(frozen=True, slots=True)
class IntentRequest:
    goal: str
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    required_capabilities: tuple[str, ...] = ()
    max_steps: int = 8

    def __post_init__(self):
        if not self.goal.strip() or not self.inputs or not self.outputs:
            raise ValueError("intent_goal_and_contracts_required")
        if not 1 <= self.max_steps <= 32:
            raise ValueError("intent_max_steps_invalid")


@dataclass(frozen=True, slots=True)
class PlannedStep:
    element_id: str
    operation_id: str
    bindings: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True, slots=True)
class CompositionPlan:
    id: str
    goal: str
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    steps: tuple[PlannedStep, ...]
    required_permissions: tuple[str, ...]
    validated: bool = True


class IntentCompositionService:
    """Contract-first planner over the existing element registry."""
    def __init__(self, runtime):
        self.runtime = runtime
        self._saved: dict[str, CompositionPlan] = {}

    def understand(self, goal: str) -> tuple[str, ...]:
        """Return transparent search terms; no inferred fact is treated as truth."""
        return tuple(dict.fromkeys(
            token.lower() for token in re.findall(r"[\w.-]+", str(goal), re.UNICODE)
            if len(token) > 1
        ))

    def propose(self, request: IntentRequest) -> CompositionPlan:
        terms = set(self.understand(request.goal))
        available: dict[str, tuple[str, str, int | None, str]] = {
            name: ("input", name, None, kind) for name, kind in request.inputs.items()
        }
        steps: list[PlannedStep] = []
        used: set[tuple[str, str]] = set()
        permissions: set[str] = set()
        manifests = [self.runtime.registry.get(key).manifest for key in self.runtime.registry.element_ids]

        def rank(item):
            manifest, operation = item
            words = {manifest.id.lower(), manifest.name.lower(), operation.id.lower(),
                     *(value.lower() for value in manifest.declared_capabilities)}
            score = sum(1 for term in terms if any(term in word for word in words))
            capability_score = sum(1 for cap in request.required_capabilities
                                   if cap in manifest.declared_capabilities)
            return (-capability_score, -score, manifest.id, operation.id)

        candidates = sorted(
            ((manifest, operation) for manifest in manifests for operation in manifest.operations),
            key=rank,
        )
        for _ in range(request.max_steps):
            selected = None
            for manifest, operation in candidates:
                key = (manifest.id, operation.id)
                if key in used:
                    continue
                bindings = []
                for field, expected in operation.inputs.items():
                    source = available.get(field)
                    if source is None or not _compatible(source[3], expected):
                        break
                    source_kind = source[0] if source[0] == "input" else f"step:{source[2]}"
                    bindings.append((field, source_kind, source[1]))
                else:
                    selected = (manifest, operation, tuple(bindings))
                    if dict(operation.outputs) == dict(request.outputs):
                        break
            if selected is None:
                break
            manifest, operation, bindings = selected
            index = len(steps)
            steps.append(PlannedStep(manifest.id, operation.id, bindings))
            used.add((manifest.id, operation.id))
            permissions.update(manifest.permissions)
            permissions.update(operation.permissions)
            for field, kind in operation.outputs.items():
                available[field] = ("step", field, index, kind)
            if dict(operation.outputs) == dict(request.outputs):
                if request.required_capabilities and not set(request.required_capabilities).issubset(
                        {cap for step in steps for cap in self.runtime.registry.get(step.element_id).manifest.declared_capabilities}):
                    continue
                digest = sha256((request.goal + repr(steps)).encode("utf-8")).hexdigest()[:16]
                return CompositionPlan(
                    f"intent-{digest}", request.goal, dict(request.inputs), dict(request.outputs),
                    tuple(steps), tuple(sorted(permissions)), True,
                )
        raise ValueError("intent_composition_not_found")

    def activate(self, plan: CompositionPlan, *, authorized_by: str,
                 permissions: tuple[str, ...] = ()) -> Composition:
        if not plan.validated or not authorized_by:
            raise PermissionError("validated_plan_and_authorization_required")
        missing = set(plan.required_permissions) - set(permissions)
        if missing:
            raise PermissionError("composition_permission_required:" + ",".join(sorted(missing)))
        composition = Composition(
            plan.id, plan.goal, self.runtime.registry, plan.inputs,
            tuple(CompositionStep(step.element_id, step.operation_id, step.bindings)
                  for step in plan.steps),
            plan.outputs, coordinator=self.runtime.coordinator, endpoints=self.runtime.endpoints,
        )
        relation_ids = []
        try:
            for target_index, step in enumerate(plan.steps):
                grouped: dict[int, list[tuple[str, str]]] = {}
                for target_field, source_kind, source_field in step.bindings:
                    if source_kind.startswith("step:"):
                        grouped.setdefault(int(source_kind.split(":", 1)[1]), []).append(
                            (target_field, source_field))
                for source_index, field_map in grouped.items():
                    source = plan.steps[source_index]
                    relation = self.runtime.coordinator.propose_relation(RelationSpec(
                        source.element_id, source.operation_id, step.element_id,
                        step.operation_id, tuple(field_map), purpose=plan.goal,
                        permissions=plan.required_permissions, composition_id=plan.id,
                    ), created_by="intent-planner")
                    relation_ids.append(relation.id)
                    self.runtime.coordinator.validate_relation(relation.id, actor="intent-planner")
                    self.runtime.coordinator.authorize_relation(
                        relation.id, authorized_by=authorized_by, permissions=permissions)
                    self.runtime.coordinator.activate_relation(relation.id, authorized=True)
            composition.bind_relation_ids(relation_ids)
            self._saved[plan.id] = plan
            return composition
        except Exception:
            composition.dissolve()
            for relation_id in relation_ids:
                self.runtime.coordinator.release_relation(relation_id, actor="intent-planner", timeout=0)
            raise

    def saved_plans(self) -> tuple[CompositionPlan, ...]:
        return tuple(self._saved[key] for key in sorted(self._saved))
