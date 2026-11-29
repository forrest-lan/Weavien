# OFES v2.1.2 — Durable Autonomy

## Scope

This candidate extends the 2.1.1 recovery protocol without replacing the Coordinator,
Element model, relation lifecycle, or business Adapters. It adds host-owned durable
checkpoint evidence and an opt-in fresh process handshake.

## Durable checkpoint sequence

`DurableCheckpointStore` uses SQLite with WAL and `BEGIN IMMEDIATE` transactions.
A stable host-owned `recovery_scope_id` is the cross-runtime namespace. It must not be
a transient PID or the per-process `runtime_id`.

`RecoveryManager.checkpoint()` allocates a monotonic sequence, writes the journal, and
commits its digest as the high-water mark. Sequence reservations and committed
high-water marks are distinct: if a process crashes after reserving a sequence but
before publishing the checkpoint, the last committed checkpoint remains usable.
Sequence gaps are therefore valid. Only the latest outstanding reservation may
advance the committed high-water mark.

The database must be stored in a host-protected location. SQLite provides atomicity
and serialization, not caller authentication, tamper resistance, or remote consensus.
Do not place it in a shared untrusted directory or on a filesystem whose locking
semantics are unknown.

## Snapshot authentication

`HMACSnapshotAuthenticator` authenticates canonical snapshot bytes with HMAC-SHA256.
The key is supplied by the Host and is never written into the journal. A minimum
32-byte key is required. The host must keep the key in an OS-protected secret store
or equivalent protected configuration and rotate it deliberately.

SHA-256 remains a corruption checksum. HMAC provides authenticity only to holders of
the shared key; it is not a hardware-backed identity, non-repudiation, or protection
against a compromised host process. A signed journal cannot be loaded without the
matching authenticator.

## Process freshness handshake

`ProcessElement(require_fresh_handshake=True)` creates a new random nonce on every
launch and requires the child `ready` message to echo `session_nonce`. The child reads
`WEAVIEN_OFES_SESSION_NONCE` from its launch environment. Restart rotates the nonce.

This is a freshness/replay check for the startup exchange, not a sandbox or strong
process identity. A process with the same OS account can generally inspect its own
environment. Existing behavior remains the default for compatibility; deployments
must explicitly enable the option and update their child protocol.

## Compatibility and authority

- No old grant is restored; relation proposals remain unprivileged.
- Recovery, fresh authorization, and activation remain separate.
- A snapshot with only one of `runtime_id` or `checkpoint_sequence` is rejected.
- Legacy snapshots with neither field remain readable for compatibility; they do not
  receive durable anti-replay protection.
- The Host owns the persistence path and HMAC key. It does not gain authority to
  activate relations or execute Element operations.
- No new OFES primitive or privileged Coordinator is introduced.

## Remaining limits

- SQLite durability depends on host filesystem and storage guarantees.
- No cross-machine consensus or distributed fencing is provided.
- The process nonce does not defend against a malicious same-user child or host.
- Process-tree/orphan cleanup after forced parent termination remains platform-specific
  and is not claimed as solved.
- External side-effect exactly-once semantics still require provider-side durable
  idempotency keys and result reconciliation.
- Durable execution-outcome journaling is not yet integrated into CompositionEngine.
