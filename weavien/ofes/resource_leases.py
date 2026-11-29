"""Relation-scoped resource leases with an explicit lifecycle.

Lease manager owns lease state, release callbacks (or stable handler IDs) and
release audit. The coordinator only associates lease identifiers with a
relation's ephemeral coupling context.

Design constraints:
* callbacks always run outside the manager lock;
* a failed release never reports success and keeps the resource key reserved;
* repeated release of a released lease is idempotent and never re-runs the
  callback;
* every state transition is explicit, fenced by a per-resource generation and
  recorded for audit;
* persistence stores identifiers and descriptors only, never callables.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from threading import RLock, Thread, current_thread
from time import monotonic
from typing import Callable, Mapping
from uuid import uuid4


class LeaseState(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    RELEASE_REQUESTED = "release_requested"
    RELEASING = "releasing"
    RELEASED = "released"
    RELEASE_FAILED = "release_failed"
    RETRY_PENDING = "retry_pending"
    FAILED_TERMINAL = "failed_terminal"


class CallbackState(str, Enum):
    NOT_REGISTERED = "not_registered"
    BOUND = "bound"
    UNBOUND = "unbound"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"


# Only these transitions are legal. A transition list is intentionally explicit
# so that expiry, release and retry can never be confused with each other.
_ALLOWED_TRANSITIONS: dict[LeaseState, frozenset[LeaseState]] = {
    LeaseState.ACTIVE: frozenset({
        LeaseState.EXPIRED, LeaseState.RELEASE_REQUESTED, LeaseState.RELEASING,
        LeaseState.FAILED_TERMINAL,
    }),
    LeaseState.EXPIRED: frozenset({
        LeaseState.RELEASE_REQUESTED, LeaseState.RELEASING, LeaseState.FAILED_TERMINAL,
    }),
    LeaseState.RELEASE_REQUESTED: frozenset({
        LeaseState.RELEASING, LeaseState.RELEASE_FAILED, LeaseState.RETRY_PENDING,
        LeaseState.FAILED_TERMINAL, LeaseState.RELEASED,
    }),
    LeaseState.RELEASING: frozenset({
        LeaseState.RELEASED, LeaseState.RELEASE_FAILED, LeaseState.RETRY_PENDING,
        LeaseState.FAILED_TERMINAL,
    }),
    LeaseState.RELEASE_FAILED: frozenset({
        LeaseState.RELEASE_REQUESTED, LeaseState.RELEASING,
        LeaseState.RETRY_PENDING, LeaseState.RELEASED,
        LeaseState.FAILED_TERMINAL,
    }),
    LeaseState.RETRY_PENDING: frozenset({
        LeaseState.RELEASE_REQUESTED, LeaseState.RELEASING, LeaseState.RELEASED,
        LeaseState.FAILED_TERMINAL,
    }),
    LeaseState.RELEASED: frozenset(),
    LeaseState.FAILED_TERMINAL: frozenset(),
}

TERMINAL_STATES = frozenset({LeaseState.RELEASED, LeaseState.FAILED_TERMINAL})
# States that still reserve the resource key.
RESERVING_STATES = frozenset({
    LeaseState.ACTIVE, LeaseState.EXPIRED, LeaseState.RELEASE_REQUESTED,
    LeaseState.RELEASING, LeaseState.RELEASE_FAILED, LeaseState.RETRY_PENDING,
})


@dataclass(frozen=True, slots=True)
class ResourceLease:
    id: str
    relation_id: str
    composition_id: str
    resource_key: str
    owner: str
    acquired_at: float
    expires_at: float
    state: LeaseState = LeaseState.ACTIVE
    last_error: str = ""
    release_attempts: int = 0
    generation: int = 0
    version: int = 1
    renewed_at: float = 0.0
    release_requested_at: float | None = None
    released_at: float | None = None
    next_retry_at: float | None = None
    callback_id: str = ""
    callback_state: str = CallbackState.NOT_REGISTERED.value
    terminal: bool = False
    callback_owner: str = ""

    @property
    def fence_token(self) -> str:
        """Stable fencing token: a stale callback can prove it is outdated."""
        return f"{self.resource_key}#{self.generation}"

    @property
    def release_key(self) -> str:
        """Idempotency key shared by every attempt of one lease generation."""
        return f"{self.id}:{self.generation}"


class ResourceLeaseManager:
    """Owns lease lifecycle; callbacks are always invoked outside its lock."""

    def __init__(self, *, clock: Callable[[], float] = monotonic,
                 journal=None, callback_timeout: float | None = None,
                 retry_base_seconds: float = 0.25,
                 retry_cap_seconds: float = 30.0,
                 max_release_attempts: int = 5):
        if callback_timeout is not None and (
                isinstance(callback_timeout, bool)
                or not isinstance(callback_timeout, (int, float))
                or not isfinite(float(callback_timeout))
                or float(callback_timeout) < 0):
            raise ValueError("invalid_lease_callback_timeout")
        if isinstance(max_release_attempts, bool) or not isinstance(max_release_attempts, int) \
                or max_release_attempts < 1:
            raise ValueError("invalid_lease_retry_limit")
        self._clock = clock
        self._lock = RLock()
        self._leases: dict[str, ResourceLease] = {}
        self._release_callbacks: dict[str, Callable[[], None] | None] = {}
        self._handlers: dict[str, Callable[[Mapping[str, object]], None]] = {}
        self._handler_owners: dict[str, str] = {}
        self._generation: dict[str, int] = {}
        self._audit: list[dict[str, object]] = []
        self._journal = journal
        self._callback_timeout = callback_timeout
        self._retry_base = max(0.0, float(retry_base_seconds))
        self._retry_cap = max(self._retry_base, float(retry_cap_seconds))
        self._max_release_attempts = max_release_attempts
        self._persistence_error = ""
        # Timed-out Python threads cannot be cancelled safely. Keep their identity
        # so no retry can overlap an attempt whose external outcome is unknown.
        self._callback_workers: dict[str, Thread] = {}
        self._uncertain_releases: set[str] = set()

    # -- registration -------------------------------------------------
    def register_release_handler(self, handler_id: str,
                                 callback: Callable[[Mapping[str, object]], None],
                                 *, owner: str = "") -> None:
        """Bind a stable, serializable handler ID to a live callable.

        The journal stores only the ID, owner and resource descriptor. After a
        restart the owning element rebinds the ID before releases resume.
        """
        if not isinstance(handler_id, str) or not handler_id.strip():
            raise ValueError("release_handler_id_required")
        if not callable(callback):
            raise TypeError("release_handler_must_be_callable")
        with self._lock:
            self._handlers[handler_id] = callback
            self._handler_owners[handler_id] = str(owner or "")

    def unbind_release_handler(self, handler_id: str) -> None:
        with self._lock:
            self._handlers.pop(handler_id, None)

    def handler_bound(self, handler_id: str) -> bool:
        with self._lock:
            return handler_id in self._handlers

    # -- lease lifecycle ----------------------------------------------
    @staticmethod
    def _validate_ttl(ttl_seconds: float) -> float:
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, (int, float)):
            raise ValueError("invalid_lease_ttl")
        ttl = float(ttl_seconds)
        if not isfinite(ttl) or ttl <= 0:
            raise ValueError("invalid_lease_ttl")
        return ttl

    def acquire(self, *, relation_id: str, composition_id: str,
                resource_key: str, owner: str, ttl_seconds: float,
                release_callback: Callable[[], None] | None = None,
                exclusive: bool = True, release_handler: str | None = None,
                handler_owner: str = "") -> ResourceLease:
        ttl = self._validate_ttl(ttl_seconds)
        if not all(isinstance(v, str) and v.strip()
                   for v in (relation_id, composition_id, resource_key, owner)):
            raise ValueError("lease_identity_fields_required")
        if release_callback is not None and not callable(release_callback):
            raise TypeError("lease_release_callback_must_be_callable")
        if release_handler is not None and (
                not isinstance(release_handler, str) or not release_handler.strip()):
            raise TypeError("lease_release_handler_must_be_identifier")
        if not isinstance(exclusive, bool):
            raise ValueError("lease_exclusive_flag_must_be_boolean")
        now = self._clock()
        with self._lock:
            if exclusive:
                conflicts = [
                    lease for lease in self._leases.values()
                    if lease.resource_key == resource_key
                    and lease.state in RESERVING_STATES
                ]
                if conflicts:
                    raise RuntimeError("resource_already_leased:" + resource_key)
            generation = self._generation.get(resource_key, 0) + 1
            self._generation[resource_key] = generation
            callback_id = str(release_handler or "")
            if release_callback is not None and not callback_id:
                callback_id = "inline:" + uuid4().hex
            callback_state = (
                CallbackState.NOT_REGISTERED.value if not callback_id else
                CallbackState.BOUND.value if release_callback is not None
                else CallbackState.UNBOUND.value
            )
            lease = ResourceLease(
                id="lease-" + uuid4().hex,
                relation_id=relation_id,
                composition_id=composition_id,
                resource_key=resource_key,
                owner=owner,
                acquired_at=now,
                expires_at=now + ttl,
                generation=generation,
                renewed_at=now,
                callback_id=callback_id,
                callback_state=callback_state,
                callback_owner=(str(handler_owner or owner) if release_handler else ""),
            )
            self._leases[lease.id] = lease
            self._release_callbacks[lease.id] = release_callback
            if callback_id and release_callback is not None and release_handler:
                self._handlers[str(release_handler)] = release_callback
                self._handler_owners[str(release_handler)] = str(handler_owner or owner)
            self._persist(lease, action="acquired")
            return lease

    def get(self, lease_id: str) -> ResourceLease:
        with self._lock:
            return self._get_locked(lease_id)

    def renew(self, lease_id: str, *, ttl_seconds: float,
              owner: str, generation: int | None = None) -> ResourceLease:
        ttl = self._validate_ttl(ttl_seconds)
        with self._lock:
            lease = self._get_locked(lease_id)
            self._assert_owner(lease, owner)
            if generation is not None and int(generation) != lease.generation:
                raise PermissionError("stale_lease_generation")
            if lease.state == LeaseState.EXPIRED:
                raise RuntimeError("lease_expired")
            if lease.state == LeaseState.ACTIVE and lease.expires_at <= self._clock():
                expired = self._replace(lease, state=LeaseState.EXPIRED,
                                        last_error="lease_expired")
                self._leases[lease_id] = expired
                self._persist(expired, action="expired")
                raise RuntimeError("lease_expired")
            if lease.state != LeaseState.ACTIVE:
                raise RuntimeError(f"lease_not_active:{lease.state.value}")
            renewed = self._replace(
                lease, state=LeaseState.ACTIVE,
                expires_at=self._clock() + ttl, renewed_at=self._clock(),
                last_error="", next_retry_at=None,
            )
            self._leases[lease_id] = renewed
            self._persist(renewed, action="renewed")
            return renewed

    def expire(self, lease_id: str) -> ResourceLease:
        """Mark an elapsed lease EXPIRED without pretending it was released."""
        with self._lock:
            lease = self._get_locked(lease_id)
            if lease.state != LeaseState.ACTIVE:
                return lease
            expired = self._replace(lease, state=LeaseState.EXPIRED,
                                    last_error="lease_expired")
            self._leases[lease_id] = expired
            self._persist(expired, action="expired")
            return expired

    def request_release(self, lease_id: str, *, owner: str,
                        generation: int | None = None) -> ResourceLease:
        """Explicit release-requested state before any callback is attempted."""
        with self._lock:
            lease = self._get_locked(lease_id)
            self._assert_owner(lease, owner)
            self._assert_generation(lease, generation)
            if lease.state == LeaseState.RELEASED:
                return lease
            if lease.state in (LeaseState.RELEASING, LeaseState.RELEASE_REQUESTED):
                raise RuntimeError("lease_release_in_progress")
            if lease.state == LeaseState.FAILED_TERMINAL:
                return lease
            requested = self._replace(
                lease, state=LeaseState.RELEASE_REQUESTED,
                release_requested_at=self._clock(),
            )
            self._leases[lease_id] = requested
            self._persist(requested, action="release_requested")
            return requested

    def release(self, lease_id: str, *, owner: str,
                generation: int | None = None,
                timeout: float | None = None) -> ResourceLease:
        with self._lock:
            lease = self._get_locked(lease_id)
            self._assert_owner(lease, owner)
            self._assert_generation(lease, generation)
            if lease.state == LeaseState.RELEASED:
                return lease
            if lease.state == LeaseState.RELEASING:
                raise RuntimeError("lease_release_in_progress")
            if lease.state == LeaseState.FAILED_TERMINAL:
                return lease
            worker = self._callback_workers.get(lease_id)
            if worker is not None and worker.is_alive():
                raise RuntimeError("release_callback_still_running")
            if lease_id in self._uncertain_releases:
                raise RuntimeError("release_callback_outcome_unknown_requires_reconciliation")
            requested = self._replace(
                lease, state=LeaseState.RELEASE_REQUESTED,
                release_requested_at=self._clock(),
                release_attempts=lease.release_attempts + 1,
            )
            self._leases[lease_id] = requested
            self._persist(requested, action="release_requested")
            releasing = self._replace(requested, state=LeaseState.RELEASING)
            self._leases[lease_id] = releasing
            self._persist(releasing, action="releasing")
            callback, callback_id, callback_state = self._resolve_callback_locked(lease_id)
            if callback is not None:
                releasing = self._replace(
                    releasing, callback_state=CallbackState.RUNNING.value)
                self._leases[lease_id] = releasing
                self._persist(releasing, action="callback_running")
            attempt = releasing.release_attempts
            self._audit_append(lease_id, attempt, "started", "",
                               callback_id=callback_id,
                               generation=releasing.generation)

        if callback is None:
            if callback_id:
                # A durable handler ID without a live binding cannot release the
                # external resource. Never report success; wait for the owner.
                with self._lock:
                    current = self._get_locked(lease_id)
                    waiting = self._replace(
                        current, state=LeaseState.RETRY_PENDING,
                        last_error="release_handler_unbound",
                        callback_state=CallbackState.UNBOUND.value,
                        next_retry_at=self._clock() + self._backoff(attempt),
                    )
                    self._leases[lease_id] = waiting
                    self._persist(waiting, action="release_handler_unbound")
                self._audit_append(lease_id, attempt, "release_handler_unbound",
                                   "release_handler_unbound", callback_id=callback_id,
                                   generation=waiting.generation)
                return waiting
            # Nothing was bound to this lease: releasing it is a state change.
            with self._lock:
                current = self._get_locked(lease_id)
                released = self._replace(
                    current, state=LeaseState.RELEASED, released_at=self._clock(),
                    last_error="", next_retry_at=None,
                    callback_state=CallbackState.NOT_REGISTERED.value,
                )
                self._leases[lease_id] = released
                self._release_callbacks.pop(lease_id, None)
                self._persist(released, action="released")
                self._audit_append(lease_id, attempt, "succeeded", "",
                                   generation=released.generation)
                return released

        effective_timeout = self._effective_timeout(timeout)
        error = ""
        timed_out = False
        try:
            self._invoke_callback(callback, releasing, effective_timeout)
        except TimeoutError:
            timed_out, error = True, "release_callback_timeout"
        except Exception as exc:  # noqa: BLE001 - audited, never swallowed silently
            error = f"{type(exc).__name__}: {exc}"

        if timed_out:
            return self._finish_failure(lease_id, error,
                                        callback_state=CallbackState.TIMED_OUT.value,
                                        attempt=attempt)
        if error:
            return self._finish_failure(lease_id, error,
                                        callback_state=CallbackState.FAILED.value,
                                        attempt=attempt)
        with self._lock:
            current = self._get_locked(lease_id)
            if current.generation != releasing.generation:
                # A newer generation owns this resource now; never mark the
                # newer lease released on behalf of a late callback.
                self._audit_append(lease_id, attempt, "stale_generation", "",
                                   generation=releasing.generation)
                raise PermissionError("stale_lease_generation")
            released = self._replace(
                current, state=LeaseState.RELEASED,
                released_at=self._clock(), last_error="",
                next_retry_at=None, terminal=False,
                callback_state=CallbackState.SUCCEEDED.value,
            )
            self._leases[lease_id] = released
            self._release_callbacks.pop(lease_id, None)
            self._persist(released, action="released")
            self._audit_append(lease_id, attempt, "succeeded", "",
                               generation=released.generation)
            return released

    def reconcile_timed_out_release(self, lease_id: str, *, owner: str,
                                    externally_released: bool,
                                    generation: int | None = None) -> ResourceLease:
        """Resolve a timed-out callback only after its worker has stopped.

        A timeout does not cancel a Python thread and cannot prove whether an
        external side effect committed. The resource owner must inspect the
        external resource and explicitly confirm its state before we either
        finalize the lease or permit another release attempt.
        """
        if not isinstance(externally_released, bool):
            raise ValueError("external_release_confirmation_must_be_boolean")
        with self._lock:
            lease = self._get_locked(lease_id)
            self._assert_owner(lease, owner)
            self._assert_generation(lease, generation)
            if lease_id not in self._uncertain_releases:
                raise RuntimeError("lease_has_no_uncertain_release")
            worker = self._callback_workers.get(lease_id)
            if worker is not None and worker.is_alive():
                raise RuntimeError("release_callback_still_running")
            self._uncertain_releases.discard(lease_id)
            if externally_released:
                resolved = self._replace(
                    lease, state=LeaseState.RELEASED, released_at=self._clock(),
                    last_error="", next_retry_at=None, terminal=False,
                    callback_state=CallbackState.SUCCEEDED.value,
                )
                action, outcome = "timeout_reconciled_released", "reconciled_released"
            else:
                resolved = self._replace(
                    lease, state=LeaseState.RETRY_PENDING,
                    last_error="owner_confirmed_resource_not_released",
                    next_retry_at=self._clock(), terminal=False,
                    callback_state=CallbackState.FAILED.value,
                )
                action, outcome = "timeout_reconciled_retryable", "reconciled_not_released"
            self._leases[lease_id] = resolved
            if externally_released:
                self._release_callbacks.pop(lease_id, None)
            self._persist(resolved, action=action)
            self._audit_append(lease_id, resolved.release_attempts, outcome, "",
                               callback_id=resolved.callback_id,
                               generation=resolved.generation)
            return resolved

    def force_release(self, lease_id: str, *, actor: str,
                      reason: str = "operator_forced") -> ResourceLease:
        """Audited escape hatch; keeps the resource key reserved and terminal."""
        with self._lock:
            lease = self._get_locked(lease_id)
            if lease.state == LeaseState.RELEASED:
                return lease
            terminal = self._replace(
                lease, state=LeaseState.FAILED_TERMINAL, terminal=True,
                last_error=str(reason or "operator_forced"),
                release_requested_at=lease.release_requested_at or self._clock(),
            )
            self._leases[lease_id] = terminal
            self._persist(terminal, action="forced_terminal")
            self._audit_append(lease_id, lease.release_attempts, "forced_terminal",
                               str(actor or "unknown"), generation=lease.generation)
            return terminal

    def retry_due_releases(self, *, now: float | None = None) -> tuple[ResourceLease, ...]:
        """Retry due leases, excluding callbacks still running or outcome-unknown."""
        moment = self._clock() if now is None else float(now)
        with self._lock:
            ids = [
                lease.id for lease in self._leases.values()
                if lease.state in (LeaseState.RETRY_PENDING, LeaseState.RELEASE_FAILED)
                and lease.id not in self._uncertain_releases
                and not (lease.id in self._callback_workers and self._callback_workers[lease.id].is_alive())
                and (lease.next_retry_at is None or lease.next_retry_at <= moment)
            ]
        results = []
        for lease_id in ids:
            with self._lock:
                lease = self._get_locked(lease_id)
                if lease.release_attempts >= self._max_release_attempts:
                    terminal = self._replace(
                        lease, state=LeaseState.FAILED_TERMINAL, terminal=True,
                        next_retry_at=None,
                        last_error=lease.last_error or "release_attempts_exhausted",
                    )
                    self._leases[lease_id] = terminal
                    self._persist(terminal, action="exhausted")
                    self._audit_append(lease_id, lease.release_attempts,
                                       "exhausted", terminal.last_error,
                                       generation=lease.generation)
                    results.append(terminal)
                    continue
                owner = lease.owner
            try:
                results.append(self.release(lease_id, owner=owner))
            except RuntimeError:
                results.append(self.get(lease_id))
        return tuple(results)

    def release_relation(self, relation_id: str, *,
                         timeout: float | None = None) -> tuple[ResourceLease, ...]:
        with self._lock:
            ids = [
                lease.id for lease in self._leases.values()
                if lease.relation_id == relation_id
                and lease.state not in TERMINAL_STATES
            ]
        results = []
        for lease_id in reversed(ids):
            try:
                lease = self.get(lease_id)
                results.append(self.release(lease_id, owner=lease.owner, timeout=timeout))
            except RuntimeError:
                results.append(self.get(lease_id))
        return tuple(results)

    def reap_expired(self) -> tuple[ResourceLease, ...]:
        """Release elapsed leases; expiry alone is never reported as released."""
        now = self._clock()
        with self._lock:
            ids = [
                lease.id for lease in self._leases.values()
                if (lease.state == LeaseState.EXPIRED
                    or (lease.state == LeaseState.ACTIVE and lease.expires_at <= now))
            ]
        results = []
        for lease_id in ids:
            self.expire(lease_id)
            lease = self.get(lease_id)
            try:
                results.append(self.release(lease_id, owner=lease.owner))
            except RuntimeError:
                results.append(self.get(lease_id))
        return tuple(results)

    def for_relation(self, relation_id: str) -> tuple[ResourceLease, ...]:
        with self._lock:
            return tuple(
                lease for lease in self._leases.values()
                if lease.relation_id == relation_id
            )

    def pending_counts(self, relation_id: str) -> dict[str, int]:
        """Drain evidence: in-flight releases, retry backlog and failures."""
        with self._lock:
            leases = [x for x in self._leases.values() if x.relation_id == relation_id]
        return {
            "total": len(leases),
            "active": sum(x.state in (LeaseState.ACTIVE, LeaseState.EXPIRED) for x in leases),
            "pendingRelease": sum(x.state in (LeaseState.RELEASE_REQUESTED,
                                              LeaseState.RELEASING,
                                              LeaseState.RETRY_PENDING) for x in leases),
            "failed": sum(x.state == LeaseState.RELEASE_FAILED for x in leases),
            "released": sum(x.state == LeaseState.RELEASED for x in leases),
            "terminalFailure": sum(x.state == LeaseState.FAILED_TERMINAL for x in leases),
        }

    def snapshot(self) -> list[dict[str, object]]:
        """Declarative evidence only: callbacks, handles and invocation data excluded."""
        with self._lock:
            return [{
                "id": x.id, "relation_id": x.relation_id,
                "composition_id": x.composition_id, "resource_key": x.resource_key,
                "owner": x.owner, "state": x.state.value,
                "release_attempts": x.release_attempts,
                "generation": x.generation, "version": x.version,
                "acquired_at": x.acquired_at, "expires_at": x.expires_at,
                "renewed_at": x.renewed_at,
                "release_requested_at": x.release_requested_at,
                "released_at": x.released_at, "next_retry_at": x.next_retry_at,
                "callback_id": x.callback_id,
                "callback_state": x.callback_state,
                "terminal": x.terminal, "last_error": x.last_error,
            } for x in self._leases.values()]

    def audit_log(self, lease_id: str | None = None) -> tuple[dict[str, object], ...]:
        with self._lock:
            rows = self._audit if lease_id is None else [
                row for row in self._audit if row.get("lease_id") == lease_id]
            return tuple(dict(row) for row in rows)

    def restore_from_journal(self) -> dict[str, object]:
        """Rebuild lease state after a process restart.

        Interrupted releases are marked retryable (never successful), expired
        active leases become EXPIRED, and handlers that the new process has not
        rebound are reported as unbound so the owner can rebind them.
        """
        if self._journal is None:
            raise RuntimeError("lease_journal_not_configured")
        rows = self._journal.load()
        now = self._clock()
        restored = interrupted = unbound = expired = 0
        with self._lock:
            for row in rows:
                try:
                    state = LeaseState(str(row.get("state") or "active"))
                except ValueError:
                    state = LeaseState.FAILED_TERMINAL
                callback_id = str(row.get("callback_id") or "")
                callback_state = str(row.get("callback_state") or "")
                last_error = str(row.get("last_error") or "")
                next_retry_at = row.get("next_retry_at")
                interrupted_callback = (
                    state == LeaseState.RELEASING
                    and callback_state == CallbackState.RUNNING.value
                )
                if state in (LeaseState.RELEASING, LeaseState.RELEASE_REQUESTED):
                    state = LeaseState.RETRY_PENDING
                    last_error = ("release_callback_outcome_unknown"
                                  if interrupted_callback else "interrupted_release")
                    next_retry_at = None if interrupted_callback else now
                    if interrupted_callback:
                        callback_state = CallbackState.TIMED_OUT.value
                    interrupted += 1
                if state == LeaseState.ACTIVE and float(row.get("expires_at") or 0) <= now:
                    state = LeaseState.EXPIRED
                    last_error = "lease_expired"
                    expired += 1
                if (callback_state == CallbackState.TIMED_OUT.value
                        or last_error in ("release_callback_timeout",
                                          "release_callback_outcome_unknown")):
                    # The prior process cannot prove whether the external side
                    # effect committed. Require owner reconciliation after restart.
                    self._uncertain_releases.add(str(row["id"]))
                if callback_id and callback_id not in self._handlers and not callback_id.startswith("inline:"):
                    callback_state = CallbackState.UNBOUND.value
                    unbound += 1
                lease = ResourceLease(
                    id=str(row["id"]), relation_id=str(row["relation_id"]),
                    composition_id=str(row["composition_id"]),
                    resource_key=str(row["resource_key"]), owner=str(row["owner"]),
                    acquired_at=float(row["acquired_at"]), expires_at=float(row["expires_at"]),
                    state=state, last_error=last_error,
                    release_attempts=int(row.get("release_attempts") or 0),
                    generation=int(row.get("generation") or 0),
                    version=int(row.get("version") or 1),
                    renewed_at=float(row.get("renewed_at") or row.get("acquired_at") or 0),
                    release_requested_at=row.get("release_requested_at"),
                    released_at=row.get("released_at"),
                    next_retry_at=next_retry_at if next_retry_at is None else float(next_retry_at),
                    callback_id=callback_id,
                    callback_state=callback_state or CallbackState.NOT_REGISTERED.value,
                    terminal=bool(row.get("terminal")),
                    callback_owner=str(row.get("callback_owner") or ""),
                )
                self._leases[lease.id] = lease
                self._release_callbacks[lease.id] = None
                self._generation[lease.resource_key] = max(
                    self._generation.get(lease.resource_key, 0), lease.generation)
                restored += 1
        return {"restored": restored, "interrupted": interrupted,
                "expired": expired, "unboundHandlers": unbound,
                "leases": [lease.id for lease in self._leases.values()],
                "handlerIds": sorted({x.callback_id for x in self._leases.values() if x.callback_id})}

    # -- internals -----------------------------------------------------
    def _get_locked(self, lease_id: str) -> ResourceLease:
        try:
            return self._leases[lease_id]
        except KeyError as exc:
            raise KeyError(f"lease_not_found:{lease_id}") from exc

    @staticmethod
    def _assert_owner(lease: ResourceLease, owner: str) -> None:
        if owner != lease.owner:
            raise PermissionError("lease_owner_mismatch")

    @staticmethod
    def _assert_generation(lease: ResourceLease, generation: int | None) -> None:
        if generation is not None and int(generation) != lease.generation:
            raise PermissionError("stale_lease_generation")

    def _replace(self, lease: ResourceLease, **changes: object) -> ResourceLease:
        target = changes.get("state", lease.state)
        current = lease.state
        if target != current and target not in _ALLOWED_TRANSITIONS[current]:
            raise RuntimeError(f"illegal_lease_transition:{current.value}->{target.value}")
        changes.setdefault("version", lease.version + 1)
        return replace(lease, **changes)

    def _resolve_callback_locked(self, lease_id: str):
        lease = self._get_locked(lease_id)
        inline = self._release_callbacks.get(lease_id)
        if inline is not None:
            return inline, lease.callback_id, CallbackState.BOUND.value
        handler_id = lease.callback_id
        if handler_id and handler_id in self._handlers:
            expected_owner = lease.callback_owner
            actual_owner = self._handler_owners.get(handler_id, "")
            if expected_owner and actual_owner != expected_owner:
                return None, handler_id, CallbackState.UNBOUND.value
            callback = self._handlers[handler_id]
            return (lambda: callback(self._descriptor(lease))), handler_id, CallbackState.BOUND.value
        if handler_id:
            return None, handler_id, CallbackState.UNBOUND.value
        return None, "", CallbackState.NOT_REGISTERED.value

    @staticmethod
    def _descriptor(lease: ResourceLease) -> dict[str, object]:
        return {"lease_id": lease.id, "relation_id": lease.relation_id,
                "resource_key": lease.resource_key, "owner": lease.owner,
                "generation": lease.generation, "fence_token": lease.fence_token,
                "release_key": lease.release_key}

    def _effective_timeout(self, timeout: float | None) -> float | None:
        value = self._callback_timeout if timeout is None else timeout
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not isfinite(float(value)) or float(value) <= 0:
            return None
        return float(value)

    def _invoke_callback(self, callback, lease: ResourceLease,
                         timeout: float | None) -> None:
        if timeout is None:
            callback()
            return
        captured: dict[str, BaseException] = {}

        def runner() -> None:
            try:
                callback()
            except BaseException as exc:  # noqa: BLE001 - reported to caller
                captured["error"] = exc
            finally:
                with self._lock:
                    if self._callback_workers.get(lease.id) is current_thread():
                        self._callback_workers.pop(lease.id, None)

        worker = Thread(target=runner, name="weavien-lease-release", daemon=True)
        with self._lock:
            existing = self._callback_workers.get(lease.id)
            if existing is not None and existing.is_alive():
                raise RuntimeError("release_callback_still_running")
            self._callback_workers[lease.id] = worker
            worker.start()
        worker.join(timeout)
        if worker.is_alive():
            with self._lock:
                self._uncertain_releases.add(lease.id)
            self._audit_append(lease.id, lease.release_attempts,
                               "timeout", "release_callback_timeout_outcome_unknown",
                               callback_id=lease.callback_id,
                               generation=lease.generation)
            raise TimeoutError("release_callback_timeout")
        error = captured.get("error")
        if error is not None:
            raise error

    def _finish_failure(self, lease_id: str, error: str, *,
                        callback_state: str, attempt: int) -> ResourceLease:
        with self._lock:
            current = self._get_locked(lease_id)
            if current.state not in (LeaseState.RELEASING, LeaseState.RELEASE_REQUESTED):
                return current
            terminal = bool(attempt >= self._max_release_attempts)
            next_retry_at = None if terminal else self._clock() + self._backoff(attempt)
            failed = self._replace(
                current, state=LeaseState.FAILED_TERMINAL if terminal else LeaseState.RELEASE_FAILED,
                last_error=str(error), callback_state=callback_state,
                next_retry_at=next_retry_at, terminal=terminal,
            )
            self._leases[lease_id] = failed
            self._persist(failed, action="release_failed")
            self._audit_append(lease_id, attempt, "failed", str(error),
                               generation=failed.generation)
            return failed

    def _backoff(self, attempt: int) -> float:
        exponent = max(0, int(attempt) - 1)
        return min(self._retry_cap, self._retry_base * (2 ** exponent))

    def _persist(self, lease: ResourceLease, *, action: str = "") -> None:
        if self._journal is None:
            return
        try:
            self._journal.save(lease, action=action)
        except Exception as exc:  # noqa: BLE001 - persistence evidence is audited
            self._persistence_error = f"{type(exc).__name__}: {exc}"
            self._audit_append(lease.id, lease.release_attempts,
                               "persistence_failed", self._persistence_error,
                               generation=lease.generation)

    def _audit_append(self, lease_id: str, attempt: int, outcome: str,
                      error: str, *, callback_id: str = "",
                      generation: int = 0) -> None:
        row = {"lease_id": lease_id, "attempt": int(attempt), "outcome": outcome,
               "error": str(error), "callback_id": callback_id,
               "generation": int(generation),
               "timestamp": float(self._clock())}
        with self._lock:
            self._audit.append(row)
            if len(self._audit) > 2000:
                del self._audit[:500]
        if self._journal is not None and outcome not in ("started",):
            try:
                self._journal.record_audit(row)
            except Exception as exc:  # noqa: BLE001
                self._persistence_error = f"{type(exc).__name__}: {exc}"
