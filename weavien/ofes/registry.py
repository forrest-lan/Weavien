"""Discovery and relationship registry; it does not own element lifecycles."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Mapping

from .element import FunctionalElement


@dataclass(frozen=True, slots=True)
class Relation:
    source_element: str
    source_operation: str
    target_element: str
    target_operation: str
    field_map: tuple[tuple[str, str], ...]


class ElementRegistry:
    def __init__(self):
        self._elements: dict[str, FunctionalElement] = {}
        self._relations: set[Relation] = set()

    def register(self, element: FunctionalElement) -> None:
        element_id = element.manifest.id
        if element_id in self._elements:
            raise ValueError(f"element_already_registered:{element_id}")
        self._elements[element_id] = element

    def unregister(self, element_id: str) -> FunctionalElement:
        element = self._elements.pop(element_id)
        self._relations = {relation for relation in self._relations
                           if relation.source_element != element_id and relation.target_element != element_id}
        return element

    def get(self, element_id: str) -> FunctionalElement:
        try:
            return self._elements[element_id]
        except KeyError as exc:
            raise KeyError(f"element_not_found:{element_id}") from exc

    def discover(self, operation_id: str) -> tuple[dict, ...]:
        found = []
        for element in self._elements.values():
            for operation in element.manifest.operations:
                if operation.id == operation_id:
                    found.append({"element_id": element.manifest.id,
                                  "element_name": element.manifest.name,
                                  "operation": operation})
        return tuple(found)

    def relate(self, relation: Relation) -> None:
        source = self.get(relation.source_element).manifest.operation(relation.source_operation)
        target = self.get(relation.target_element).manifest.operation(relation.target_operation)
        source_outputs, target_inputs = source.outputs, target.inputs
        mapping = dict(relation.field_map)
        if len(mapping) != len(relation.field_map):
            raise ValueError("duplicate_relation_mapping")
        if not mapping or not set(mapping).issubset(target_inputs):
            raise ValueError("relation_must_map_valid_target_inputs")
        for target_field, source_field in mapping.items():
            if source_field not in source_outputs:
                raise ValueError(f"relation_source_field_missing:{source_field}")
            if source_outputs[source_field] != target_inputs[target_field] and "any" not in (
                    source_outputs[source_field], target_inputs[target_field]):
                raise TypeError(f"relation_type_mismatch:{source_field}:{target_field}")
        self._relations.add(relation)

    def remove_relation(self, relation: Relation) -> None:
        self._relations.discard(relation)

    @property
    def relations(self) -> tuple[Relation, ...]:
        return tuple(sorted(self._relations, key=lambda item: (
            item.source_element, item.source_operation, item.target_element, item.target_operation)))

    @property
    def element_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._elements))


# Capability discovery is metadata-only. It deliberately does not own or start
# provider processes; lifecycle remains with the host/runtime.
@dataclass(frozen=True, slots=True)
class CapabilityRecord:
    provider_id: str
    manifest: object
    state: str = "online"
    metadata: Mapping[str, str] = field(default_factory=dict)
    last_seen: str = ""

    def supports(self, operation_id: str, inputs: Mapping[str, str] | None = None,
                 outputs: Mapping[str, str] | None = None) -> bool:
        try:
            operation = self.manifest.operation(operation_id)
        except (AttributeError, KeyError):
            return False
        for expected, actual in ((inputs or {}, operation.inputs), (outputs or {}, operation.outputs)):
            for key, kind in expected.items():
                if key not in actual or (actual[key] != kind and "any" not in (actual[key], kind)):
                    return False
        return True


class CapabilityRegistry:
    """Small in-memory directory of provider capabilities and liveness state."""
    def __init__(self):
        self._records: dict[str, CapabilityRecord] = {}
        self._lock = RLock()

    def register(self, provider_id: str, manifest, *, metadata: Mapping[str, str] | None = None) -> CapabilityRecord:
        if not provider_id or not getattr(manifest, "id", None):
            raise ValueError("provider_id_and_manifest_required")
        record = CapabilityRecord(
            provider_id=provider_id, manifest=manifest, state="online",
            metadata=dict(metadata or {}),
            last_seen=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            if provider_id in self._records and self._records[provider_id].state == "online":
                raise ValueError(f"provider_already_online:{provider_id}")
            self._records[provider_id] = record
        return record

    def heartbeat(self, provider_id: str) -> CapabilityRecord:
        with self._lock:
            current = self._records[provider_id]
            updated = CapabilityRecord(
                provider_id=current.provider_id, manifest=current.manifest, state="online",
                metadata=current.metadata, last_seen=datetime.now(timezone.utc).isoformat(),
            )
            self._records[provider_id] = updated
            return updated

    def mark_offline(self, provider_id: str) -> CapabilityRecord:
        with self._lock:
            current = self._records[provider_id]
            updated = CapabilityRecord(
                provider_id=current.provider_id, manifest=current.manifest, state="offline",
                metadata=current.metadata, last_seen=current.last_seen,
            )
            self._records[provider_id] = updated
            return updated

    def discover(self, operation_id: str, *, inputs: Mapping[str, str] | None = None,
                 outputs: Mapping[str, str] | None = None, include_offline: bool = False) -> tuple[CapabilityRecord, ...]:
        with self._lock:
            records = tuple(self._records.values())
        return tuple(sorted(
            (record for record in records
             if (include_offline or record.state == "online")
             and record.supports(operation_id, inputs, outputs)),
            key=lambda item: (item.manifest.id, item.provider_id),
        ))

    def get(self, provider_id: str) -> CapabilityRecord:
        with self._lock:
            return self._records[provider_id]

    def remove(self, provider_id: str) -> CapabilityRecord:
        with self._lock:
            return self._records.pop(provider_id)

    @property
    def provider_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._records))


class CapabilityRouter:
    """Resolve interchangeable providers by contract; failover is explicit."""
    def __init__(self, registry: CapabilityRegistry):
        self.registry = registry
        self._endpoints: dict[str, object] = {}
        self._lock = RLock()

    def attach(self, provider_id: str, endpoint, *, metadata: Mapping[str, str] | None = None) -> CapabilityRecord:
        manifest = getattr(endpoint, "manifest", None)
        if manifest is None:
            raise TypeError("provider_endpoint_manifest_required")
        with self._lock:
            record = self.registry.register(provider_id, manifest, metadata=metadata)
            self._endpoints[provider_id] = endpoint
            return record

    def detach(self, provider_id: str, *, offline: bool = True):
        with self._lock:
            endpoint = self._endpoints.pop(provider_id, None)
            if provider_id in self.registry.provider_ids:
                if offline:
                    self.registry.mark_offline(provider_id)
                else:
                    self.registry.remove(provider_id)
            return endpoint

    def discover(self, operation_id: str, *, inputs: Mapping[str, str] | None = None,
                 outputs: Mapping[str, str] | None = None) -> tuple[CapabilityRecord, ...]:
        records = self.registry.discover(operation_id, inputs=inputs, outputs=outputs)
        with self._lock:
            available = [r for r in records if r.provider_id in self._endpoints]
        return tuple(sorted(available, key=lambda r: (self._priority(r), r.provider_id)))

    @staticmethod
    def _priority(record: CapabilityRecord) -> int:
        try:
            return int(record.metadata.get("priority", "100"))
        except (TypeError, ValueError):
            return 100

    def invoke(self, operation_id: str, payload: Mapping[str, object], *,
               retry_safe: bool = False, context=None) -> dict:
        candidates = self.discover(operation_id)
        if not candidates:
            raise RuntimeError(f"capability_unavailable:{operation_id}")
        operations = [record.manifest.operation(operation_id) for record in candidates]
        # A provider with a broader side-effect contract must never be reached
        # through a retry policy inferred from a different provider.
        if retry_safe and any(operation.side_effects and not operation.idempotent
                              for operation in operations):
            raise ValueError("failover_retry_for_side_effecting_operation_forbidden")
        permission_sets = {tuple(operation.permissions) for operation in operations}
        if len(permission_sets) > 1:
            raise ValueError("provider_permission_contract_mismatch")
        last_error = None
        for index, record in enumerate(candidates):
            with self._lock:
                endpoint = self._endpoints.get(record.provider_id)
            if endpoint is None:
                self.registry.mark_offline(record.provider_id)
                continue
            try:
                return endpoint.invoke(operation_id, payload, context)
            except Exception as exc:
                last_error = exc
                self.registry.mark_offline(record.provider_id)
                if not retry_safe:
                    raise
                if index == len(candidates) - 1:
                    break
        if last_error is not None:
            raise RuntimeError(f"all_providers_failed:{operation_id}") from last_error
        raise RuntimeError(f"capability_unavailable:{operation_id}")
