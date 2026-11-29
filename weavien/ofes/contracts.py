"""Small, implementation-neutral contracts for the OFES experiment.

An element is described only by its externally observable operations.  Its
implementation remains private to the adapter that owns it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class OperationContract:
    id: str
    inputs: Mapping[str, str] = field(default_factory=dict)
    outputs: Mapping[str, str] = field(default_factory=dict)
    permissions: tuple[str, ...] = ()
    side_effects: bool = False
    # External-effect retries require an explicit provider guarantee.
    idempotent: bool = False

    def __post_init__(self) -> None:
        if not self.id or not isinstance(self.id, str):
            raise ValueError("operation id is required")
        for schema_name, schema in (("inputs", self.inputs), ("outputs", self.outputs)):
            if not isinstance(schema, Mapping):
                raise TypeError(f"{schema_name} must be a mapping")
            if any(not isinstance(key, str) or not key for key in schema):
                raise ValueError(f"invalid {schema_name} field")
            if any(value not in {"string", "number", "integer", "boolean", "object", "array", "any"}
                   for value in schema.values()):
                raise ValueError(f"unsupported {schema_name} field type")
        if len(set(self.permissions)) != len(self.permissions):
            raise ValueError("duplicate operation permission")
        if not isinstance(self.side_effects, bool) or not isinstance(self.idempotent, bool):
            raise TypeError("operation_effect_flags_must_be_boolean")


class ElementLifecycle(str, Enum):
    CREATED = "created"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


class ElementHealth(str, Enum):
    """Observed health, separate from whether an Element accepts work."""
    NORMAL = "normal"
    DEGRADED = "degraded"
    TIMED_OUT = "timed_out"
    UNREACHABLE = "unreachable"
    CRASHED = "crashed"
    RECOVERING = "recovering"


class ElementRunState(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
    DRAINING = "draining"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class ResourceRequirement:
    id: str
    kind: str
    required: bool = True
    description: str = ""

    def __post_init__(self) -> None:
        if not self.id or not self.kind:
            raise ValueError("resource_id_and_kind_required")


@dataclass(frozen=True, slots=True)
class ElementManifest:
    id: str
    version: str
    name: str
    operations: tuple[OperationContract, ...]
    capabilities: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    resources: tuple[ResourceRequirement, ...] = ()
    ownership: str = "self"
    dependencies: tuple[str, ...] = ()
    state_contract: Mapping[str, str] = field(default_factory=dict)
    presentation: Mapping[str, Any] = field(default_factory=dict)
    concurrency: str = "shared"
    primitive_type: str = "capability"

    def __post_init__(self) -> None:
        if not self.id or not self.version or not self.name:
            raise ValueError("element id, version and name are required")
        operation_ids = [item.id for item in self.operations]
        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("duplicate operation id")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("duplicate element capability")
        if len(set(self.permissions)) != len(self.permissions):
            raise ValueError("duplicate element permission")
        resource_ids = [item.id for item in self.resources]
        if len(resource_ids) != len(set(resource_ids)):
            raise ValueError("duplicate element resource")
        if not self.ownership or not isinstance(self.ownership, str):
            raise ValueError("element ownership is required")
        if (any(not isinstance(item, str) or not item for item in self.dependencies)
                or len(set(self.dependencies)) != len(self.dependencies)
                or self.id in self.dependencies):
            raise ValueError("invalid element dependencies")
        if not isinstance(self.state_contract, Mapping) or not isinstance(self.presentation, Mapping):
            raise TypeError("state_contract_and_presentation_must_be_mappings")
        if self.concurrency not in {"shared", "serialized", "exclusive"}:
            raise ValueError("invalid element concurrency")
        if not self.primitive_type or not isinstance(self.primitive_type, str):
            raise ValueError("element primitive type is required")

    def operation(self, operation_id: str) -> OperationContract:
        for operation in self.operations:
            if operation.id == operation_id:
                return operation
        raise KeyError(f"operation_not_found:{self.id}:{operation_id}")

    @property
    def declared_capabilities(self) -> tuple[str, ...]:
        return self.capabilities or tuple(operation.id for operation in self.operations)


@dataclass(frozen=True, slots=True)
class InvocationContext:
    permissions: frozenset[str] = frozenset()
    invocation_id: str = ""
    relation_id: str = ""
    composition_id: str = ""
    # Monotonic deadline. Zero means no deadline.
    deadline: float = 0.0


def value_matches(value: Any, expected: str) -> bool:
    if expected == "any":
        return True
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    return False


def validate_payload(payload: Mapping[str, Any], schema: Mapping[str, str], label: str) -> None:
    if not isinstance(payload, Mapping):
        raise TypeError(f"{label}_must_be_object")
    missing = set(schema) - set(payload)
    extra = set(payload) - set(schema)
    if missing:
        raise ValueError(f"{label}_missing_fields:{','.join(sorted(missing))}")
    if extra:
        raise ValueError(f"{label}_unknown_fields:{','.join(sorted(extra))}")
    for key, expected in schema.items():
        if not value_matches(payload[key], expected):
            raise TypeError(f"{label}_invalid_type:{key}:{expected}")
