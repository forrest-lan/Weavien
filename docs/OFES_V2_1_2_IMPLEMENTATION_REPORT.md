# Weavien OFES v2.1.2 — Durable Autonomy Implementation Report

## Base and scope

- Base: uploaded `Weavien-2.1.1-OFES-Resilience-Verification.zip`.
- Scope: OFES recovery journal, checkpoint sequencing, process startup freshness.
- Existing 2.1.1 and 2.1.0 packages are not modified.
- No CM6, DocumentAPI, FileSystemService, AIService, RAG, PluginRuntime, or business Adapter changes.

## Implemented

1. `DurableCheckpointStore`: SQLite/WAL persistence, atomic monotonic sequence reservations,
   committed digest high-water marks, cross-manager/process serialization, and crash-safe
   separation of reserved versus committed checkpoints.
2. `HMACSnapshotAuthenticator`: host-supplied key, HMAC-SHA256 signing and verification;
   key is not stored in the snapshot or journal.
3. `RecoveryJournal`: optional authenticated envelopes, checksum plus authentication checks,
   atomic replacement, file fsync and best-effort parent-directory fsync.
4. `RecoveryManager`: optional durable store and stable host-owned recovery scope; checkpoint
   sequence allocation persists across runtime recreation.
5. Strict metadata pair validation: `runtime_id` and `checkpoint_sequence` must both exist
   or both be absent. Partial metadata no longer falls through to legacy compatibility.
6. `ProcessElement`: optional fresh startup handshake nonce, regenerated on each process
   launch/restart and required in the child's ready response.
7. Public exports for the new store and authenticator.

## Verification

- OFES suite: **121 passed**.
- Full Python suite: **418 passed, 1 skipped, 57 subtests passed**.
- Python compileall: passed.
- Tests include restart continuity, HMAC tampering, key requirement, partial metadata,
  same-sequence conflicts, crash-after-reservation behavior, concurrent sequence allocation,
  fresh nonce rotation, and stale nonce rejection.

## Adoption requirements

The durable features are opt-in APIs, not silently enabled by the application host.
To enable durable recovery, the Host must:

- choose a stable `recovery_scope_id` for the installation/recovery domain;
- store the SQLite database in a protected writable directory;
- create `DurableCheckpointStore(path)` and pass it plus the stable scope to
  `RecoveryManager(checkpoint_store=..., recovery_scope_id=...)`;
- optionally create `HMACSnapshotAuthenticator` from a host-managed secret of at least
  32 bytes and pass it to `RecoveryJournal(authenticator=...)`;
- protect and rotate the key using an explicit migration procedure.

To enable fresh process handshakes, the child worker must echo the launch-provided
`WEAVIEN_OFES_SESSION_NONCE` as `session_nonce` in its `ready` response and the Host must
construct `ProcessElement(..., require_fresh_handshake=True)`.

## Security and compatibility limits

- SQLite locking is local-host coordination, not distributed consensus or cross-host fencing.
- Database protection and HMAC key protection are Host responsibilities.
- HMAC proves possession of a shared key, not hardware identity or non-repudiation.
- The process nonce detects stale startup responses; it is not a sandbox and does not
  defend against a malicious process running as the same OS user.
- Legacy snapshots with neither identity field remain readable but receive no durable
  anti-replay protection. Partial new-format metadata is rejected.
- Fresh process handshake remains opt-in for compatibility; current application workers
  have not all been migrated to the nonce protocol.
- Durable external invocation outcome journaling, process-tree supervision, orphan cleanup,
  and provider-side exactly-once idempotency remain future work.
- Windows GUI, Windows onedir packaging, real local AI, forced parent-kill behavior and
  multi-host storage behavior have not been tested in this environment.

## Rollback

Use the untouched 2.1.1 ZIP as the immediate rollback baseline. The new SQLite checkpoint
store is separate host state; archive it before rollback. Do not delete it automatically.
Older runtimes should not be assumed to understand authenticated journals or the durable
scope protocol. Restore using the same 2.1.2 code and trusted Host key, or deliberately
create a fresh recovery domain with an explicit migration decision.
