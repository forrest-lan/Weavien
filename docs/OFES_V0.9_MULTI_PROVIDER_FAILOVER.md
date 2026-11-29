# OFES v0.9 — Multi-provider Selection and Safe Failover

Date: 2026-11-07  
Base: Weavien 2.0 OFES v0.8 Capability Registry / Multi-Coordinator.

## Objective

Verify that multiple independent providers can offer the same capability, that a router can select a provider by public contract and declared priority, and that a failed provider can be bypassed without unsafe duplicate side effects.

## Implemented

### CapabilityRouter

- Attaches endpoints to provider identities already described by manifests.
- Discovers providers by operation ID and input/output schema.
- Selects deterministically by numeric `priority` metadata (lower value first), then provider ID.
- Keeps endpoint lifecycle separate from the metadata-only CapabilityRegistry.
- Marks a provider offline after an invocation failure.
- Supports failover only when the caller explicitly sets `retry_safe=True`.
- Refuses retry-safe routing if any matching provider declares `side_effects=True`.
- Rejects providers whose permission contracts disagree.
- Allows provider detach/offline without deleting provider identity.

### Process failure handling

- The subprocess stdout pump now emits an EOF sentinel when the provider exits.
- An exited process is detected immediately instead of waiting for the full invocation timeout.
- Added a real subprocess crash fixture and verified failover to a second in-process provider.

## Changed files

- `weavien/ofes/registry.py`
- `weavien/ofes/process.py`
- `weavien/ofes/__init__.py`
- `tests/ofes/test_capability_router.py`
- `tests/ofes/test_process_router_failover.py`
- `tests/ofes/fixtures/process_knowledge_crash.py`

## Validation

- OFES suite: 33 passed.
- Daily Templates / Knowledge Discovery / RAG targeted tests: 16 passed.
- Full Python suite: 325 passed, 1 skipped, 1 failed, 57 subtests passed.
- JavaScript suite: 62 passed.
- Python compileall: passed.

The sole full-suite failure remains the known stale Direct Bridge generated HTML parity test. `public/bridge/main.html` lacks the current source IDs `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan`. This is unrelated to v0.9; generated bridge assets were not hand-edited.

## Safety boundary

The router does not automatically retry side-effecting operations. Failover after an invocation error is opt-in and permitted only for operations whose provider contracts all declare no side effects. This is conservative because a failed provider may have performed work before losing its response.

This remains a local in-process router over attached endpoints. It is not a distributed consensus service, remote discovery protocol, authentication system, or sandbox.

## Not yet validated

- Windows GUI and packaged EXE.
- Remote/network provider transport.
- Concurrent health checking and provider lease expiry.
- Cross-coordinator shared registry consistency.
- Exactly-once execution (not promised).
