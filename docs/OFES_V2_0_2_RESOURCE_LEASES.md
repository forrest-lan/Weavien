# OFES v2.0.2 — Resource Lease Manager

## Responsibility boundary

- `OFESCoordinator` controls relation lifecycle and records lease IDs in the relation-local `CouplingContext`.
- `ResourceLeaseManager` owns lease records, exclusive resource-key reservations, expiry, and release callbacks.
- An Element remains the owner of its implementation and provides its own cleanup callback.
- Release callbacks execute outside coordinator and lease-manager locks.

A lease is not a transfer of permanent ownership. It is a time-bounded agreement to hold a resource for one active relation.

## Lifecycle

```text
ACTIVE
  ├─ renew ───────────────> ACTIVE (new expiry)
  ├─ explicit release ────> RELEASING ──success──> RELEASED
  │                                      └failure─> RELEASE_FAILED
  └─ TTL expires ─────────> RELEASING ──success──> RELEASED
                                         └failure─> RELEASE_FAILED
```

`RELEASE_FAILED` keeps the resource key reserved. A retry is allowed; a new owner cannot acquire that key while cleanup is uncertain.

## Coordinator API

```python
lease = coordinator.acquire_lease(
    relation_id,
    resource_key="workspace:/project/cache",
    owner="unit.document",
    ttl_seconds=60,
    release_callback=close_project_cache,
)

lease = coordinator.renew_lease(
    relation_id, lease.id,
    owner="unit.document",
    ttl_seconds=120,
)

lease = coordinator.release_lease(
    relation_id, lease.id,
    owner="unit.document",
)

# Inspect lease records; inspection also runs the expiry reaper.
leases = coordinator.relation_leases(relation_id)

# Explicit maintenance hook; there is intentionally no hidden timer thread.
expired_or_failed = coordinator.reap_expired_leases()

# Drains in-flight calls, releases every relation lease, and decouples.
result = coordinator.release_relation(relation_id, timeout=30)
```

The `owner` must be one of the relation's source or target Element IDs. Owner identity is checked on renew and explicit release. System-level relation cleanup may release all leases as part of a previously authorized lifecycle transition.

## Release and recovery guarantees

1. Relation state changes to `RELEASING` or `SUSPENDED` before waiting, so no new invocation or lease acquisition can enter.
2. Existing invocations drain before relation-wide cleanup starts.
3. Resource callbacks run outside coordinator locks.
4. Successful callbacks are recorded as `RELEASED`; repeated release is idempotent.
5. Failed callbacks remain `RELEASE_FAILED`, retain their callback for retry, and keep the resource key reserved.
6. A relation cannot resume while any lease remains unreleased.
7. Concurrent relation cleanup is serialized; a callback is not run twice by two simultaneous relation-release requests.
8. Unregistering an Element drains and cleans its dependent relations but does not destroy the Element endpoint itself.

## Important operational notes

- TTL uses a monotonic process clock. `expires_at` is meaningful only within the current runtime process; it is not a wall-clock timestamp.
- There is no background timer. Call `reap_expired_leases()` from the host's normal maintenance cycle, or let acquisition, inspection, renewal, suspension, and release paths trigger it.
- Release callbacks should be idempotent. A process crash after an external side effect but before the lease state is committed cannot provide exactly-once external cleanup without cooperation from the resource provider.
- Lease records and callbacks are in-memory. Durable crash recovery and orphan-resource reconciliation remain a separate next phase.
- `owner` is an application-level identifier, not a cryptographically authenticated principal. A trusted identity/consent provider is still required for strong identity guarantees.
- `exclusive=False` is an explicit opt-out from resource-key exclusivity and should only be used for resources designed for shared access.

## Failure handling

If a release callback fails, relation cleanup returns `FAILED` with `resource_release_failed`. Retry `suspend_relation()` or `release_relation()` after the resource provider becomes available. Do not call `resume_relation()` until cleanup succeeds; the coordinator enforces this.

## Scope

This milestone implements runtime-local lease ownership, renewal, expiration, cleanup, failure retention, and relation-level integration. It does not yet persist leases across process restarts or implement a durable orphan-resource reconciler.
