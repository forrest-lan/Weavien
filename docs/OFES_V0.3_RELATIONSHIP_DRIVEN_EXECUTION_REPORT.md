# Weavien OFES v0.3 — Relationship-driven execution

Date: 2026-11-07
Base: Weavien 2.0 OFES Architecture Rulebook v1.6

## Scope delivered

This iteration upgrades the existing OFES prototype from relationship metadata plus direct element calls to relationship-gated execution.

### Runtime behavior
- Composition receives the existing OFES coordinator and endpoint directory.
- Before executing, it verifies that every relationship required by the composition is still active.
- Each operation is dispatched through `LocalEndpointDirectory`, not by reaching into element handlers from the composition.
- Dissolving relationships blocks the composition while leaving member elements independently callable.
- Detaching an endpoint suspends its coordinator relationships; the detached element object remains usable by its owner.
- Composition execution records completed steps and, on failure, attaches a structured `execution_trace` and `composition_step` to the original exception. Original exception types are preserved.

### Authorization and side effects
- Existing per-operation permission checks remain enforced at the element boundary.
- Storage continues to use the existing FileSystemService and workspace-root constraint.
- Relation activation still requires explicit authorization.
- No automatic file writes are introduced; callers must explicitly provide `workspace.write`.

## Files changed
- `weavien/ofes/composition.py`
- `weavien/ofes/weavien_adapters.py`
- `tests/ofes/test_weavien_adapters.py`

## Validation
- Full Python suite: see final run result.
- Existing Weavien adapter, permission, workspace path and independent-unit tests retained.
- Added tests for relationship dissolution blocking composition, endpoint detach suspending relationships without destroying the unit, and partial execution traces.

## Known limitations / intentionally deferred
- This is a local in-process endpoint directory. Remote/network endpoints are not implemented.
- Execution is sequential. There is no distributed transaction or automatic compensation for side effects already completed before a later step fails.
- Timeouts and cooperative cancellation are not yet part of the operation contract.
- Idempotency keys are not yet enforced by endpoint implementations.
- Identity/authentication of remote element providers, capability trust and signed manifests are future work.
- A completed storage write cannot be automatically rolled back. The execution trace reports this boundary; it does not pretend to provide atomic transactions.

## Architecture decision
The coordinator remains control-plane metadata only. Invocation payloads and actual execution remain on the data plane. Composition orchestrates relationships but does not own or merge member element internals.
