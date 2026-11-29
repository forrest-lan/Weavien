"""Lightweight control-plane coordination for autonomous OFES elements.

The coordinator stores public manifests and relationship metadata only. It never
stores element handlers, owns element lifecycles, or carries invocation payloads.
Actual invocation remains with the element endpoint/runtime.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from threading import Condition, RLock
from time import monotonic
from typing import Any, Mapping
from uuid import uuid4

from .contracts import ElementHealth, ElementManifest, ElementRunState
from .resource_leases import (
    TERMINAL_STATES, LeaseState, ResourceLease, ResourceLeaseManager,
)


class RelationState(str, Enum):
    PROPOSED = "proposed"
    VALIDATING = "validating"
    AUTHORIZED = "authorized"
    ACTIVE = "active"
    PAUSED = "paused"
    DRAINING = "draining"
    RELEASING = "releasing"
    DECOUPLED = "decoupled"
    FAILED = "failed"
    # Compatibility states retained for the v1.x API.  New callers use
    # pause_relation/release_relation and receive PAUSED/DECOUPLED.
    SUSPENDED = "suspended"
    DISSOLVED = "dissolved"


@dataclass(frozen=True, slots=True)
class RelationSpec:
    source_element: str
    source_operation: str
    target_element: str
    target_operation: str
    # target input field -> source output field
    field_map: tuple[tuple[str, str], ...]
    purpose: str = "composition"
    permissions: tuple[str, ...] = ()
    composition_id: str = ""


@dataclass(frozen=True, slots=True)
class RelationEvent:
    sequence: int
    state: RelationState
    action: str
    actor: str
    timestamp: str
    detail: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class CouplingContext:
    """Ephemeral, relation-local state; never shared between compositions."""
    relation_id: str
    composition_id: str
    created_at: str
    session_state: dict[str, Any] = field(default_factory=dict)
    leases: set[str] = field(default_factory=set)


@dataclass(frozen=True, slots=True)
class RelationRecord:
    id: str
    spec: RelationSpec
    state: RelationState
    created_by: str
    version: int = 1
    authorized_by: str = ""
    required_permissions: tuple[str, ...] = ()
    granted_permissions: tuple[str, ...] = ()
    error: str = ""
    history: tuple[RelationEvent, ...] = ()
    artifacts: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class ElementStatusRecord:
    element_id: str
    health: ElementHealth = ElementHealth.NORMAL
    run_state: ElementRunState = ElementRunState.IDLE
    accepting: bool = True
    reason: str = ""
    updated_at: str = ""


class OFESCoordinator:
    """Metadata-only coordinator: discovery, contract checks and relation lifecycle."""

    def __init__(self, *, lease_journal=None, clock=None,
                 lease_callback_timeout: float | None = None):
        self._manifests: dict[str, ElementManifest] = {}
        self._relations: dict[str, RelationRecord] = {}
        self._lock = RLock()
        self._condition = Condition(self._lock)
        self._contexts: dict[str, CouplingContext] = {}
        self._in_flight: dict[str, int] = {}
        self._invocations: dict[str, dict[str, int]] = {}
        self._invocation_sequence = 0
        self._drain_records: dict[str, dict[str, Any]] = {}
        self._cleanup_in_progress: set[str] = set()
        self._clock = clock or monotonic
        self._lease_manager = ResourceLeaseManager(
            clock=self._clock, journal=lease_journal,
            callback_timeout=lease_callback_timeout,
        )
        self._event_sequence = 0
        self._element_status: dict[str, ElementStatusRecord] = {}
        self._faults: list[dict[str, Any]] = []
        self._runtime_id = uuid4().hex
        self._snapshot_sequence = 0

    def register(self, manifest: ElementManifest) -> None:
        if not isinstance(manifest, ElementManifest):
            raise TypeError("element_manifest_required")
        with self._lock:
            if manifest.id in self._manifests:
                raise ValueError(f"element_already_registered:{manifest.id}")
            self._manifests[manifest.id] = manifest
            self._element_status[manifest.id] = ElementStatusRecord(
                manifest.id, updated_at=datetime.now(timezone.utc).isoformat())

    def replace_manifest(self, manifest: ElementManifest) -> None:
        """Replace implementation metadata for an existing element without changing its identity."""
        if not isinstance(manifest, ElementManifest):
            raise TypeError("element_manifest_required")
        with self._lock:
            previous = self._manifest(manifest.id)
            previous_contracts = {
                op.id: (dict(op.inputs), dict(op.outputs), tuple(op.permissions),
                        op.side_effects, op.idempotent)
                for op in previous.operations
            }
            replacement_contracts = {
                op.id: (dict(op.inputs), dict(op.outputs), tuple(op.permissions),
                        op.side_effects, op.idempotent)
                for op in manifest.operations
            }
            if previous_contracts != replacement_contracts:
                raise ValueError("replacement_contract_incompatible")
            self._manifests[manifest.id] = manifest

    def unregister(self, element_id: str) -> None:
        """Remove public presence and safely suspend dependent relations."""
        with self._lock:
            if element_id not in self._manifests:
                raise KeyError(f"element_not_found:{element_id}")
            del self._manifests[element_id]
            self._element_status.pop(element_id, None)
            affected = [
                relation_id for relation_id, record in self._relations.items()
                if element_id in (record.spec.source_element, record.spec.target_element)
            ]
        for relation_id in affected:
            self.suspend_relation(relation_id, actor="member-unregistered")

    def report_element_status(self, element_id: str, *, health: ElementHealth | str,
                              run_state: ElementRunState | str = ElementRunState.IDLE,
                              accepting: bool | None = None, reason: str = "") -> ElementStatusRecord:
        """Record provider-observed state and isolate only dependent relations.

        The coordinator does not probe, restart or take ownership of the Element.
        A terminal/unreachable report stops new work on relations containing the
        Element; unrelated compositions remain active.
        """
        health = health if isinstance(health, ElementHealth) else ElementHealth(health)
        run_state = (run_state if isinstance(run_state, ElementRunState)
                     else ElementRunState(run_state))
        isolated = health in {ElementHealth.TIMED_OUT, ElementHealth.UNREACHABLE,
                              ElementHealth.CRASHED, ElementHealth.RECOVERING}
        if accepting is None:
            accepting = not isolated and run_state not in {
                ElementRunState.DRAINING, ElementRunState.STOPPED}
        with self._lock:
            self._manifest(element_id)
            record = ElementStatusRecord(
                element_id, health, run_state, bool(accepting), str(reason),
                datetime.now(timezone.utc).isoformat())
            self._element_status[element_id] = record
            if health != ElementHealth.NORMAL:
                self._faults.append({
                    "element_id": element_id, "health": health.value,
                    "run_state": run_state.value, "reason": str(reason),
                    "timestamp": record.updated_at,
                })
            if isolated or not record.accepting:
                for relation_id, relation in tuple(self._relations.items()):
                    if (relation.state == RelationState.ACTIVE and element_id in
                            (relation.spec.source_element, relation.spec.target_element)):
                        self._relations[relation_id] = self._transition(
                            relation, RelationState.FAILED, "element-isolated",
                            element_id, error=f"element_{health.value}:{reason}".rstrip(":"))
            return record

    def element_status(self, element_id: str) -> ElementStatusRecord:
        with self._lock:
            self._manifest(element_id)
            return self._element_status[element_id]

    def begin_element_recovery(self, element_id: str, *, reason: str = "") -> ElementStatusRecord:
        return self.report_element_status(
            element_id, health=ElementHealth.RECOVERING,
            run_state=ElementRunState.DRAINING, accepting=False, reason=reason)

    def complete_element_recovery(self, manifest: ElementManifest) -> ElementStatusRecord:
        """Verify identity/version/contracts, but never reuse relation grants."""
        with self._lock:
            current = self._manifest(manifest.id)
            if current.version != manifest.version:
                raise ValueError("recovery_element_version_mismatch")
            if current.ownership != manifest.ownership:
                raise ValueError("recovery_element_identity_mismatch")
            if current.declared_capabilities != manifest.declared_capabilities:
                raise ValueError("recovery_element_capability_mismatch")
            current_contracts = {(x.id, tuple(sorted(x.inputs.items())),
                                  tuple(sorted(x.outputs.items())),
                                  x.permissions, x.side_effects, x.idempotent)
                                 for x in current.operations}
            recovered_contracts = {(x.id, tuple(sorted(x.inputs.items())),
                                    tuple(sorted(x.outputs.items())),
                                    x.permissions, x.side_effects, x.idempotent)
                                   for x in manifest.operations}
            if current_contracts != recovered_contracts:
                raise ValueError("recovery_element_contract_mismatch")
        return self.report_element_status(manifest.id, health=ElementHealth.NORMAL,
                                          run_state=ElementRunState.IDLE,
                                          accepting=True, reason="recovery_checked")

    def discover(self, operation_id: str | None = None) -> tuple[dict, ...]:
        with self._lock:
            found = []
            for manifest in self._manifests.values():
                for operation in manifest.operations:
                    if operation_id is None or operation.id == operation_id:
                        found.append({"element_id": manifest.id, "element_name": manifest.name,
                                      "version": manifest.version, "operation": operation})
            return tuple(sorted(found, key=lambda item: (item["element_id"], item["operation"].id)))

    def compatible_targets(self, source_element: str, source_operation: str) -> tuple[dict, ...]:
        """Discover target operations using public contracts only.

        Same-name fields are proposed automatically; callers still choose a
        target, propose a relation and obtain authorization.
        """
        with self._lock:
            source = self._manifest(source_element).operation(source_operation)
            matches = []
            for manifest in self._manifests.values():
                if manifest.id == source_element:
                    continue
                for operation in manifest.operations:
                    field_map = []
                    for target_field, target_type in operation.inputs.items():
                        source_type = source.outputs.get(target_field)
                        if source_type is not None and (
                            source_type == target_type or "any" in (source_type, target_type)
                        ):
                            field_map.append((target_field, target_field))
                    if field_map:
                        matches.append({
                            "element_id": manifest.id,
                            "operation_id": operation.id,
                            "field_map": tuple(field_map),
                        })
            return tuple(sorted(matches, key=lambda item: (
                item["element_id"], item["operation_id"])))

    def relationship_suggestions(self, *, target_element: str | None = None) -> tuple[dict, ...]:
        """Find complete contract matches without proposing or authorizing them."""
        with self._lock:
            existing = {
                (r.spec.source_element, r.spec.source_operation,
                 r.spec.target_element, r.spec.target_operation)
                for r in self._relations.values()
                if r.state not in (RelationState.DISSOLVED, RelationState.DECOUPLED)
            }
            suggestions = []
            for source_manifest in self._manifests.values():
                for source in source_manifest.operations:
                    for target_manifest in self._manifests.values():
                        if source_manifest.id == target_manifest.id:
                            continue
                        if target_element and target_manifest.id != target_element:
                            continue
                        for target in target_manifest.operations:
                            key = (source_manifest.id, source.id, target_manifest.id, target.id)
                            if key in existing or not target.inputs:
                                continue
                            mapping = []
                            for target_field, target_type in target.inputs.items():
                                source_type = source.outputs.get(target_field)
                                if source_type is None or (
                                    source_type != target_type and "any" not in (source_type, target_type)
                                ):
                                    mapping = []
                                    break
                                mapping.append((target_field, target_field))
                            if mapping:
                                suggestions.append({
                                    "source_element": source_manifest.id,
                                    "source_operation": source.id,
                                    "target_element": target_manifest.id,
                                    "target_operation": target.id,
                                    "field_map": tuple(mapping),
                                })
            return tuple(sorted(suggestions, key=lambda item: (
                item["target_element"], item["target_operation"],
                item["source_element"], item["source_operation"])))

    def propose_relation(self, spec: RelationSpec, *, created_by: str = "local-user") -> RelationRecord:
        with self._lock:
            source_manifest = self._manifest(spec.source_element)
            target_manifest = self._manifest(spec.target_element)
            source = source_manifest.operation(spec.source_operation)
            target = target_manifest.operation(spec.target_operation)
            mapping = dict(spec.field_map)
            if not mapping or len(mapping) != len(spec.field_map):
                raise ValueError("relation_field_map_invalid")
            if not set(mapping).issubset(target.inputs):
                raise ValueError("relation_target_input_missing")
            for target_field, source_field in mapping.items():
                if source_field not in source.outputs:
                    raise ValueError(f"relation_source_output_missing:{source_field}")
                actual, expected = source.outputs[source_field], target.inputs[target_field]
                if actual != expected and "any" not in (actual, expected):
                    raise TypeError(f"relation_type_mismatch:{source_field}:{target_field}")
            relation_id = f"rel-{uuid4().hex}"
            event = self._new_event(RelationState.PROPOSED, "proposed", created_by)
            required_permissions = (
                set(spec.permissions)
                | set(source_manifest.permissions) | set(source.permissions)
                | set(target_manifest.permissions) | set(target.permissions)
            )
            record = RelationRecord(
                relation_id, spec, RelationState.PROPOSED, created_by,
                required_permissions=tuple(sorted(required_permissions)),
                history=(event,),
            )
            self._relations[relation_id] = record
            return record

    def validate_relation(self, relation_id: str, *, actor: str = "runtime") -> RelationRecord:
        """Revalidate both public contracts before authorization."""
        with self._lock:
            record = self._relation(relation_id)
            if record.state not in (RelationState.PROPOSED, RelationState.FAILED):
                raise ValueError(f"relation_cannot_validate:{record.state.value}")
            # Reuse the same public-contract validation path without creating a
            # second relation or touching either element implementation.
            self._validate_spec(record.spec)
            updated = self._transition(record, RelationState.VALIDATING, "validated", actor, error="")
            self._relations[relation_id] = updated
            return updated

    def activate_relation(self, relation_id: str, *, authorized: bool) -> RelationRecord:
        if authorized is not True:
            raise PermissionError("relation_activation_requires_authorization")
        with self._lock:
            record = self._relation(relation_id)
            self._ensure_members_present(record.spec)
            if record.state != RelationState.AUTHORIZED:
                raise ValueError(f"relation_not_authorized:{record.state.value}")
            self._validate_spec(record.spec)
            if set(record.required_permissions) - set(record.granted_permissions):
                raise PermissionError("relation_permissions_not_granted")
            updated = self._transition(
                record, RelationState.ACTIVE, "activated",
                record.authorized_by or record.created_by,
                authorized_by=record.authorized_by or record.created_by,
            )
            self._relations[relation_id] = updated
            self._contexts.setdefault(relation_id, CouplingContext(
                relation_id, record.spec.composition_id or "default",
                datetime.now(timezone.utc).isoformat(),
            ))
            return updated

    def authorize_relation(self, relation_id: str, *, authorized_by: str,
                           permissions: tuple[str, ...] | None = None) -> RelationRecord:
        if not authorized_by:
            raise PermissionError("relation_authorization_identity_required")
        with self._lock:
            record = self._relation(relation_id)
            if record.state != RelationState.VALIDATING:
                raise ValueError(f"relation_not_validated:{record.state.value}")
            self._validate_spec(record.spec)
            granted = tuple(sorted(set(permissions or ())))
            missing = set(record.required_permissions) - set(granted)
            if missing:
                raise PermissionError("relation_permission_required:" + ",".join(sorted(missing)))
            updated = self._transition(
                record, RelationState.AUTHORIZED, "authorized", authorized_by,
                authorized_by=authorized_by, granted_permissions=granted,
            )
            self._relations[relation_id] = updated
            return updated

    def establish_relation(self, relation_id: str, *, authorized_by: str,
                           permissions: tuple[str, ...] | None = None) -> RelationRecord:
        """Convenience path that preserves the mandatory validate→authorize→activate order."""
        self.validate_relation(relation_id, actor=authorized_by)
        self.authorize_relation(
            relation_id, authorized_by=authorized_by, permissions=permissions)
        return self.activate_relation(relation_id, authorized=True)

    def resume_relation(self, relation_id: str, *, authorized: bool) -> RelationRecord:
        if authorized is not True:
            raise PermissionError("relation_resume_requires_authorization")
        self.reap_expired_leases()
        with self._lock:
            record = self._relation(relation_id)
            if record.state not in (RelationState.SUSPENDED, RelationState.PAUSED, RelationState.FAILED):
                raise ValueError(f"relation_not_suspended:{record.state.value}")
            if record.error in ("authorization_revoked", "recovery_requires_fresh_authorization"):
                raise PermissionError("relation_requires_fresh_authorization")
            self._ensure_members_present(record.spec)
            self._assert_relation_leases_released(relation_id)
            self._validate_spec(record.spec)
            validating = self._transition(record, RelationState.VALIDATING,
                                          "resume-validated", "resume-authority")
            self._relations[relation_id] = validating
            authorized_record = self._transition(
                validating, RelationState.AUTHORIZED, "resume-authorized",
                record.authorized_by or "resume-authority",
                authorized_by=record.authorized_by or "resume-authority",
                granted_permissions=record.granted_permissions,
                error="",
            )
            self._relations[relation_id] = authorized_record
        return self.activate_relation(relation_id, authorized=True)

    def pause_relation(self, relation_id: str, *, actor: str = "runtime") -> RelationRecord:
        with self._lock:
            record = self._relation(relation_id)
            if record.state == RelationState.PAUSED:
                return record
            if record.state != RelationState.ACTIVE:
                raise ValueError(f"relation_not_active:{record.state.value}")
            updated = self._transition(record, RelationState.PAUSED, "paused", actor)
            self._relations[relation_id] = updated
            return updated

    def revoke_relation_authorization(self, relation_id: str, *, actor: str) -> RelationRecord:
        """Revoke grants for future work without silently killing in-flight calls."""
        if not isinstance(actor, str) or not actor.strip():
            raise PermissionError("authorization_revocation_identity_required")
        with self._lock:
            record = self._relation(relation_id)
            if record.state not in (RelationState.ACTIVE, RelationState.AUTHORIZED,
                                    RelationState.PAUSED):
                raise ValueError(f"relation_cannot_revoke:{record.state.value}")
            if (record.state == RelationState.PAUSED and not record.granted_permissions
                    and not record.authorized_by):
                return record
            updated = self._transition(
                record, RelationState.PAUSED, "authorization-revoked", actor,
                authorized_by="", granted_permissions=(), error="authorization_revoked")
            self._relations[relation_id] = updated
            return updated

    def suspend_relation(self, relation_id: str, *, actor: str = "runtime",
                         timeout: float = 30.0) -> RelationRecord:
        """Stop intake, drain in-flight work, release leases, retain resumable relation."""
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout < 0:
            raise ValueError("invalid_suspend_timeout")
        deadline = monotonic() + float(timeout)
        with self._condition:
            record = self._relation(relation_id)
            while relation_id in self._cleanup_in_progress:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("relation_cleanup_in_progress")
                self._condition.wait(remaining)
                record = self._relation(relation_id)
            if record.state in (RelationState.DISSOLVED, RelationState.DECOUPLED):
                return record
            if record.state == RelationState.RELEASING:
                raise RuntimeError("relation_release_in_progress")
            self._cleanup_in_progress.add(relation_id)
            if record.state != RelationState.SUSPENDED:
                suspended = self._transition(
                    record, RelationState.SUSPENDED, "suspended", actor)
                self._relations[relation_id] = suspended

        try:
            with self._condition:
                while self._in_flight.get(relation_id, 0):
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        current = self._relation(relation_id)
                        failed = self._transition(
                            current, RelationState.FAILED, "suspend-drain-timeout", actor,
                            error="in_flight_drain_timeout",
                        )
                        self._relations[relation_id] = failed
                        return failed
                    self._condition.wait(remaining)

            lease_results = self._lease_manager.release_relation(relation_id)
            failed_leases = [
                lease for lease in lease_results if lease.state != LeaseState.RELEASED
            ]
            with self._condition:
                current = self._relation(relation_id)
                context = self._contexts.get(relation_id)
                if failed_leases:
                    failed = self._transition(
                        current, RelationState.FAILED, "suspend-resource-release-failed",
                        actor, error="resource_release_failed",
                    )
                    self._relations[relation_id] = failed
                    return failed
                if context is not None:
                    context.session_state.clear()
                    context.leases.clear()
                    self._contexts.pop(relation_id, None)
                return self._relation(relation_id)
        finally:
            with self._condition:
                self._cleanup_in_progress.discard(relation_id)
                self._condition.notify_all()

    def dissolve_relation(self, relation_id: str) -> RelationRecord:
        """Legacy terminal transition, after draining work and releasing all leases."""
        with self._lock:
            record = self._relation(relation_id)
            if record.state == RelationState.DISSOLVED:
                return record
        released = self.release_relation(relation_id, actor="legacy-api")
        if released.state != RelationState.DECOUPLED:
            return released
        with self._lock:
            record = self._relation(relation_id)
            updated = self._transition(record, RelationState.DISSOLVED, "dissolved", "legacy-api")
            self._relations[relation_id] = updated
            self._contexts.pop(relation_id, None)
            return updated

    def release_relation(self, relation_id: str, *, actor: str = "runtime",
                         timeout: float = 30.0) -> RelationRecord:
        """Stop intake, drain work, release leases, then decouple idempotently."""
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout < 0:
            raise ValueError("invalid_release_timeout")
        deadline = monotonic() + float(timeout)
        with self._condition:
            record = self._relation(relation_id)
            while relation_id in self._cleanup_in_progress:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("relation_cleanup_in_progress")
                self._condition.wait(remaining)
                record = self._relation(relation_id)
            if record.state in (RelationState.DECOUPLED, RelationState.DISSOLVED):
                return record
            self._cleanup_in_progress.add(relation_id)
            releasing = self._transition(record, RelationState.RELEASING, "release-started", actor)
            self._relations[relation_id] = releasing

        try:
            with self._condition:
                while self._in_flight.get(relation_id, 0):
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        current = self._relation(relation_id)
                        failed = self._transition(
                            current, RelationState.FAILED, "release-timeout", actor,
                            error="in_flight_drain_timeout",
                        )
                        self._relations[relation_id] = failed
                        return failed
                    self._condition.wait(remaining)

            # Release callbacks may call other services; never execute them while
            # holding the coordinator lock.
            lease_results = self._lease_manager.release_relation(relation_id)
            failed_leases = [
                lease for lease in lease_results if lease.state != LeaseState.RELEASED
            ]
            with self._condition:
                current = self._relation(relation_id)
                context = self._contexts.get(relation_id)
                if failed_leases:
                    failed = self._transition(
                        current, RelationState.FAILED, "resource-release-failed", actor,
                        error="resource_release_failed",
                    )
                    self._relations[relation_id] = failed
                    if context is not None:
                        context.leases.update(lease.id for lease in failed_leases)
                    return failed
                if context is not None:
                    context.session_state.clear()
                    context.leases.clear()
                self._contexts.pop(relation_id, None)
                decoupled = self._transition(current, RelationState.DECOUPLED, "decoupled", actor)
                self._relations[relation_id] = decoupled
                return decoupled
        finally:
            with self._condition:
                self._cleanup_in_progress.discard(relation_id)
                self._condition.notify_all()

    def drain_relation(self, relation_id: str, *, actor: str = "runtime",
                       timeout: float = 30.0, cancel_in_flight: bool = False) -> dict[str, Any]:
        """Verifiable drain protocol: evidence, never a bare success boolean.

        Order: refuse admission (DRAINING), wait for every tracked in-flight
        invocation, release relation leases, retry due releases, process every
        release callback. Drained only when in-flight, pending releases and
        failed releases are all zero. DRAINING is retained; decoupling is a
        separate, explicit step (release_relation / force_release_relation).
        """
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout < 0:
            raise ValueError("invalid_drain_timeout")
        deadline = self._clock() + float(timeout)
        with self._condition:
            record = self._relation(relation_id)
            while relation_id in self._cleanup_in_progress:
                remaining = deadline - self._clock()
                if remaining <= 0:
                    return self._drain_evidence(relation_id, drained=False,
                                                reason="relation_cleanup_in_progress")
                self._condition.wait(remaining)
                record = self._relation(relation_id)
            if record.state in (RelationState.DECOUPLED, RelationState.DISSOLVED):
                return self._drain_evidence(relation_id, drained=True,
                                            reason="already_released")
            self._cleanup_in_progress.add(relation_id)
        try:
            with self._condition:
                current = self._relation(relation_id)
                if current.state == RelationState.ACTIVE:
                    current = self._transition(current, RelationState.DRAINING,
                                               "drain-started", actor,
                                               _detail={"cancelInFlight": bool(cancel_in_flight)})
                    self._relations[relation_id] = current
            with self._condition:
                while self._in_flight.get(relation_id, 0):
                    remaining = deadline - self._clock()
                    if remaining <= 0:
                        return self._drain_evidence(relation_id, drained=False,
                                                    reason="in_flight_drain_timeout")
                    self._condition.wait(remaining)
            # Callbacks may call other services; never hold the coordinator lock.
            self._lease_manager.release_relation(relation_id)
            self._lease_manager.retry_due_releases(now=self._clock())
            counts = self._lease_manager.pending_counts(relation_id)
            failed = [x for x in self._lease_manager.for_relation(relation_id)
                      if x.state in (LeaseState.RELEASE_FAILED, LeaseState.FAILED_TERMINAL)]
            drained = (
                int(self._in_flight.get(relation_id, 0)) == 0
                and counts["pendingRelease"] == 0
                and counts["failed"] == 0
                and counts["terminalFailure"] == 0
                and not failed
            )
            reason = "" if drained else (
                "in_flight_drain_timeout" if self._in_flight.get(relation_id, 0)
                else "resource_release_failed" if (counts["failed"] or failed)
                else "release_pending")
            evidence = self._drain_evidence(relation_id, drained=drained, reason=reason)
            evidence["leaseCounts"] = dict(counts)
            evidence["failedLeases"] = [x.id for x in failed]
            evidence["actor"] = str(actor)
            if drained:
                with self._lock:
                    self._drain_records[relation_id] = dict(evidence)
            return evidence
        finally:
            with self._condition:
                self._cleanup_in_progress.discard(relation_id)
                self._condition.notify_all()

    def _drain_evidence(self, relation_id: str, *, drained: bool,
                        reason: str) -> dict[str, Any]:
        counts = self._lease_manager.pending_counts(relation_id)
        with self._lock:
            record = self._relations.get(relation_id)
            return {
                "relation_id": relation_id,
                "drained": bool(drained),
                "reason": str(reason),
                "state": record.state.value if record is not None else "unknown",
                "inFlight": int(self._in_flight.get(relation_id, 0)),
                "inFlightTokens": dict(self._invocations.get(relation_id) or {}),
                "leaseCounts": counts,
                "captured_at": datetime.now(timezone.utc).isoformat(),
            }

    def drain_evidence(self, relation_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._drain_records.get(relation_id)
            return dict(record) if record is not None else None

    def lease_counts(self, relation_id: str) -> dict[str, int]:
        # Evidence query: valid even for leases restored for a relation whose
        # metadata is not registered in this process.
        return self._lease_manager.pending_counts(relation_id)

    def force_release_relation(self, relation_id: str, *, actor: str,
                               reason: str = "") -> RelationRecord:
        """Audited forced termination, explicitly distinct from a normal drain."""
        if not isinstance(actor, str) or not actor.strip():
            raise PermissionError("forced_release_identity_required")
        self._lease_manager.reap_expired()
        with self._condition:
            record = self._relation(relation_id)
            if record.state in (RelationState.DECOUPLED, RelationState.DISSOLVED):
                return record
            for lease in self._lease_manager.for_relation(relation_id):
                if lease.state not in TERMINAL_STATES:
                    self._lease_manager.force_release(
                        lease.id, actor=actor, reason=reason or "forced_relation_release")
            forced = self._transition(
                record, RelationState.DECOUPLED, "forced-release", actor,
                error="forced_release:" + (str(reason) or "operator_requested"),
                _detail={"forced": True, "reason": str(reason or "")},
            )
            self._relations[relation_id] = forced
            self._contexts.pop(relation_id, None)
            self._invocations.pop(relation_id, None)
            self._faults.append({
                "relation_id": relation_id, "kind": "forced_release",
                "actor": str(actor), "reason": str(reason or ""),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            return forced

    def recover_leases(self) -> dict[str, Any]:
        """Process-restart hook: restore journal state and audit the outcome."""
        report = self._lease_manager.restore_from_journal()
        self._lease_manager.reap_expired()
        relations = sorted({str(row["relation_id"]) for row in self._lease_manager.snapshot()})
        report["relations"] = relations
        report["pending"] = {
            relation_id: self._lease_manager.pending_counts(relation_id)
            for relation_id in relations
        }
        self._faults.append({
            "kind": "lease_recovery", "restored": report.get("restored", 0),
            "interrupted": report.get("interrupted", 0),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        return report

    def fail_relation(self, relation_id: str, error: str, *, actor: str = "runtime") -> RelationRecord:
        with self._lock:
            record = self._relation(relation_id)
            updated = self._transition(
                record, RelationState.FAILED, "failed", actor, error=str(error or "relation_failed"))
            self._relations[relation_id] = updated
            return updated

    def recover_relation(self, relation_id: str, *, authorized: bool) -> RelationRecord:
        if authorized is not True:
            raise PermissionError("relation_recovery_requires_authorization")
        self.reap_expired_leases()
        with self._lock:
            record = self._relation(relation_id)
            if record.state != RelationState.FAILED:
                raise ValueError(f"relation_not_failed:{record.state.value}")
            self._assert_relation_leases_released(relation_id)
            updated = self._transition(record, RelationState.PAUSED, "recovered", "local-user", error="")
            updated = self._replace(
                updated, authorized_by="", granted_permissions=(),
                error="recovery_requires_fresh_authorization")
            self._relations[relation_id] = updated
            return updated

    def begin_invocation(self, relation_id: str, *, token: str | None = None) -> CouplingContext:
        """Admission point. Only ACTIVE relations accept new in-flight work."""
        with self._condition:
            record = self._relation(relation_id)
            if record.state != RelationState.ACTIVE:
                raise RuntimeError(f"relation_not_accepting_tasks:{record.state.value}")
            self._invocation_sequence += 1
            invocation_token = str(token or f"inv-{self._invocation_sequence}")
            tokens = self._invocations.setdefault(relation_id, {})
            tokens[invocation_token] = tokens.get(invocation_token, 0) + 1
            self._in_flight[relation_id] = self._in_flight.get(relation_id, 0) + 1
            return self._contexts.setdefault(relation_id, CouplingContext(
                relation_id, record.spec.composition_id or "default",
                datetime.now(timezone.utc).isoformat(),
            ))

    def end_invocation(self, relation_id: str, *, token: str | None = None) -> None:
        with self._condition:
            count = self._in_flight.get(relation_id, 0)
            if count <= 1:
                self._in_flight.pop(relation_id, None)
            else:
                self._in_flight[relation_id] = count - 1
            tokens = self._invocations.get(relation_id)
            if tokens and token is not None:
                if tokens.get(str(token), 0) <= 1:
                    tokens.pop(str(token), None)
                else:
                    tokens[str(token)] -= 1
            self._condition.notify_all()

    def in_flight_invocations(self, relation_id: str) -> dict[str, Any]:
        """Drain evidence: identities and counts, never a single boolean."""
        with self._lock:
            self._relation(relation_id)
            return {
                "count": int(self._in_flight.get(relation_id, 0)),
                "tokens": dict(self._invocations.get(relation_id) or {}),
            }

    def acquire_lease(self, relation_id: str, *, resource_key: str, owner: str,
                      ttl_seconds: float,
                      release_callback=None, exclusive: bool = True,
                      release_handler: str | None = None,
                      handler_owner: str = "") -> ResourceLease:
        """Acquire a relation-scoped resource lease while the relation is active."""
        self.reap_expired_leases()
        with self._condition:
            record = self._relation(relation_id)
            if record.state != RelationState.ACTIVE:
                raise RuntimeError(f"relation_not_accepting_leases:{record.state.value}")
            if owner not in (record.spec.source_element, record.spec.target_element):
                raise PermissionError("lease_owner_not_relation_member")
            lease = self._lease_manager.acquire(
                relation_id=relation_id,
                composition_id=record.spec.composition_id or "default",
                resource_key=resource_key, owner=owner, ttl_seconds=ttl_seconds,
                release_callback=release_callback, exclusive=exclusive,
                release_handler=release_handler, handler_owner=handler_owner,
            )
            context = self._contexts.setdefault(relation_id, CouplingContext(
                relation_id, record.spec.composition_id or "default",
                datetime.now(timezone.utc).isoformat(),
            ))
            context.leases.add(lease.id)
            return lease

    def renew_lease(self, relation_id: str, lease_id: str, *,
                    owner: str, ttl_seconds: float) -> ResourceLease:
        self.reap_expired_leases()
        with self._condition:
            record = self._relation(relation_id)
            if record.state != RelationState.ACTIVE:
                raise RuntimeError(f"relation_not_accepting_leases:{record.state.value}")
            lease = self._lease_manager.get(lease_id)
            if lease.relation_id != relation_id:
                raise PermissionError("lease_relation_mismatch")
            return self._lease_manager.renew(
                lease_id, ttl_seconds=ttl_seconds, owner=owner)

    def release_lease(self, relation_id: str, lease_id: str, *,
                      owner: str, generation: int | None = None) -> ResourceLease:
        lease = self._lease_manager.get(lease_id)
        if lease.relation_id != relation_id:
            raise PermissionError("lease_relation_mismatch")
        result = self._lease_manager.release(lease_id, owner=owner, generation=generation)
        with self._lock:
            if result.state == LeaseState.RELEASED:
                context = self._contexts.get(relation_id)
                if context is not None:
                    context.leases.discard(lease_id)
            elif result.state == LeaseState.RELEASE_FAILED:
                record = self._relation(relation_id)
                if record.state == RelationState.ACTIVE:
                    self._relations[relation_id] = self._transition(
                        record, RelationState.FAILED, "lease-release-failed",
                        owner, error="resource_release_failed")
        return result

    def get_lease(self, lease_id: str) -> ResourceLease:
        return self._lease_manager.get(lease_id)

    def relation_leases(self, relation_id: str) -> tuple[ResourceLease, ...]:
        with self._lock:
            self._relation(relation_id)
        self.reap_expired_leases()
        return self._lease_manager.for_relation(relation_id)

    def reap_expired_leases(self) -> tuple[ResourceLease, ...]:
        """Explicit maintenance hook; no hidden timer or background thread."""
        expired = self._lease_manager.reap_expired()
        with self._lock:
            for lease in expired:
                if lease.state == LeaseState.RELEASED:
                    context = self._contexts.get(lease.relation_id)
                    if context is not None:
                        context.leases.discard(lease.id)
                elif lease.state in (LeaseState.RELEASE_FAILED, LeaseState.RETRY_PENDING,
                                     LeaseState.FAILED_TERMINAL):
                    record = self._relations.get(lease.relation_id)
                    if record is not None and record.state in (
                            RelationState.ACTIVE, RelationState.DRAINING):
                        self._relations[lease.relation_id] = self._transition(
                            record, RelationState.FAILED, "lease-expiry-release-failed",
                            "lease-manager", error="resource_release_failed")
        return expired

    def retry_due_releases(self) -> tuple[ResourceLease, ...]:
        """Retry scheduled release callbacks without reopening relation grants."""
        retried = self._lease_manager.retry_due_releases()
        with self._lock:
            for lease in retried:
                if lease.state == LeaseState.FAILED_TERMINAL:
                    record = self._relations.get(lease.relation_id)
                    if record is not None and record.state in (
                            RelationState.ACTIVE, RelationState.DRAINING):
                        self._relations[lease.relation_id] = self._transition(
                            record, RelationState.FAILED, "lease-release-exhausted",
                            "lease-manager", error="resource_release_failed")
        return retried

    def coupling_context(self, relation_id: str) -> CouplingContext:
        with self._lock:
            try:
                return self._contexts[relation_id]
            except KeyError as exc:
                raise KeyError(f"coupling_context_not_found:{relation_id}") from exc

    def preserve_artifact(self, relation_id: str, artifact: Mapping[str, Any]) -> RelationRecord:
        with self._lock:
            record = self._relation(relation_id)
            updated = self._replace(record, artifacts=record.artifacts + (dict(artifact),))
            self._relations[relation_id] = updated
            return updated

    def recovery_snapshot(self) -> dict[str, Any]:
        """Persist evidence, never permission grants, payloads or executable handlers."""
        with self._lock:
            self._snapshot_sequence += 1
            return {
                "snapshot_version": 1,
                "runtime_id": self._runtime_id,
                "checkpoint_sequence": self._snapshot_sequence,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "manifests": [{
                    "element_id": m.id, "version": m.version,
                    "ownership": m.ownership,
                    "capabilities": list(m.declared_capabilities),
                    "operations": [{
                        "id": op.id, "inputs": dict(op.inputs),
                        "outputs": dict(op.outputs),
                        "permissions": list(op.permissions),
                        "side_effects": op.side_effects,
                        "idempotent": op.idempotent,
                    } for op in m.operations],
                }
                              for m in sorted(self._manifests.values(), key=lambda x: x.id)],
                "relations": [{
                    "relation_id": x.id, "state": x.state.value,
                    "source_element": x.spec.source_element,
                    "source_operation": x.spec.source_operation,
                    "target_element": x.spec.target_element,
                    "target_operation": x.spec.target_operation,
                    "field_map": [list(pair) for pair in x.spec.field_map],
                    "purpose": x.spec.purpose,
                    "composition_id": x.spec.composition_id,
                    "permissions": list(x.spec.permissions),
                    "required_permissions": list(x.required_permissions),
                } for x in sorted(self._relations.values(), key=lambda x: x.id)],
                "leases": self._lease_manager.snapshot(),
                # Drain evidence is observational: in-flight identities, lease
                # counts and the last verified drain result per relation.
                "drain": [{
                    "relation_id": relation_id,
                    "in_flight": int(self._in_flight.get(relation_id, 0)),
                    "invocations": dict(self._invocations.get(relation_id) or {}),
                    "lease_counts": self._lease_manager.pending_counts(relation_id),
                    "verified": self._drain_records.get(relation_id, {}).get("drained"),
                } for relation_id in sorted(self._relations)],
                # Evidence only. RecoveryManager never interprets these rows as
                # restart, cleanup, authorization or invocation commands.
                "faults": [dict(row) for row in self._faults],
            }

    def reauthorize_relation(self, relation_id: str, *, authorized_by: str,
                             permissions: tuple[str, ...]) -> RelationRecord:
        """Fresh authorization gate after a recovery proposal; never auto-activates."""
        if not isinstance(authorized_by, str) or not authorized_by.strip():
            raise PermissionError("relation_authorization_identity_required")
        if not isinstance(permissions, tuple):
            raise TypeError("explicit_permission_tuple_required")
        with self._lock:
            record = self._relation(relation_id)
            if record.state not in (RelationState.PROPOSED, RelationState.PAUSED,
                                    RelationState.SUSPENDED, RelationState.FAILED):
                raise ValueError(f"relation_cannot_reauthorize:{record.state.value}")
            self._ensure_members_present(record.spec)
            self._assert_relation_leases_released(relation_id)
            self._validate_spec(record.spec)
            granted = tuple(sorted(set(permissions)))
            missing = set(record.required_permissions) - set(granted)
            if missing:
                raise PermissionError("relation_permission_required:" + ",".join(sorted(missing)))
            validating = self._transition(record, RelationState.VALIDATING,
                                          "recovery-validated", authorized_by)
            self._relations[relation_id] = validating
            authorized = self._transition(validating, RelationState.AUTHORIZED,
                                          "recovery-authorized", authorized_by,
                                          authorized_by=authorized_by,
                                          granted_permissions=granted, error="")
            self._relations[relation_id] = authorized
            return authorized

    def relation_history(self, relation_id: str) -> tuple[RelationEvent, ...]:
        with self._lock:
            return self._relation(relation_id).history

    def relations(self, *, include_dissolved: bool = False) -> tuple[RelationRecord, ...]:
        with self._lock:
            records = self._relations.values()
            if not include_dissolved:
                records = (r for r in records if r.state not in (
                    RelationState.DISSOLVED, RelationState.DECOUPLED))
            return tuple(sorted(records, key=lambda r: r.id))

    def manifest(self, element_id: str) -> ElementManifest:
        with self._lock:
            return self._manifest(element_id)

    @property
    def revision(self) -> int:
        with self._lock:
            return sum(record.version for record in self._relations.values())

    def _manifest(self, element_id: str) -> ElementManifest:
        try:
            return self._manifests[element_id]
        except KeyError as exc:
            raise KeyError(f"element_not_found:{element_id}") from exc

    def _relation(self, relation_id: str) -> RelationRecord:
        try:
            return self._relations[relation_id]
        except KeyError as exc:
            raise KeyError(f"relation_not_found:{relation_id}") from exc

    def _assert_relation_leases_released(self, relation_id: str) -> None:
        outstanding = [
            lease for lease in self._lease_manager.for_relation(relation_id)
            if lease.state != LeaseState.RELEASED
        ]
        if outstanding:
            raise RuntimeError("relation_resources_not_released")

    def _ensure_members_present(self, spec: RelationSpec) -> None:
        self._manifest(spec.source_element)
        self._manifest(spec.target_element)

    def _validate_spec(self, spec: RelationSpec) -> None:
        source = self._manifest(spec.source_element).operation(spec.source_operation)
        target = self._manifest(spec.target_element).operation(spec.target_operation)
        mapping = dict(spec.field_map)
        if not mapping or len(mapping) != len(spec.field_map) or not set(mapping).issubset(target.inputs):
            raise ValueError("relation_field_map_invalid")
        for target_field, source_field in mapping.items():
            if source_field not in source.outputs:
                raise ValueError(f"relation_source_output_missing:{source_field}")
            actual, expected = source.outputs[source_field], target.inputs[target_field]
            if actual != expected and "any" not in (actual, expected):
                raise TypeError(f"relation_type_mismatch:{source_field}:{target_field}")

    def _new_event(self, state: RelationState, action: str, actor: str,
                   detail: Mapping[str, Any] | None = None) -> RelationEvent:
        self._event_sequence += 1
        return RelationEvent(
            self._event_sequence, state, action, actor,
            datetime.now(timezone.utc).isoformat(), dict(detail or {}),
        )

    @staticmethod
    def _replace(record: RelationRecord, **changes) -> RelationRecord:
        values = {name: getattr(record, name) for name in RelationRecord.__dataclass_fields__}
        values.update(changes)
        return RelationRecord(**values)

    def _transition(self, record: RelationRecord, state: RelationState,
                    action: str, actor: str, *, _detail: Mapping[str, Any] | None = None,
                    **changes) -> RelationRecord:
        event = self._new_event(state, action, actor,
                                {"from": record.state.value, **dict(_detail or {})})
        return self._replace(
            record, state=state, version=record.version + 1,
            history=record.history + (event,), **changes,
        )


class LocalEndpointDirectory:
    """Local data-plane resolver, deliberately separate from the coordinator."""

    def __init__(self):
        self._endpoints = {}
        self._lock = RLock()

    def attach(self, element) -> None:
        element_id = element.manifest.id
        with self._lock:
            if element_id in self._endpoints:
                raise ValueError(f"endpoint_already_attached:{element_id}")
            self._endpoints[element_id] = element

    def detach(self, element_id: str):
        with self._lock:
            try:
                return self._endpoints.pop(element_id)
            except KeyError as exc:
                raise KeyError(f"endpoint_not_found:{element_id}") from exc

    def invoke(self, element_id: str, operation_id: str, payload: Mapping,
               context=None) -> dict:
        with self._lock:
            endpoint = self._endpoints.get(element_id)
        if endpoint is None:
            raise KeyError(f"endpoint_unavailable:{element_id}")
        # Invocation occurs directly at the endpoint; the coordinator is not in this path.
        return endpoint.invoke(operation_id, payload, context)
