# OFES v1.0 — Self-Organization Proposal Protocol

Date: 2026-11-07
Base: Weavien 2.0 OFES v0.9 Multi-Provider Failover.

## Objective

Allow functional units to express capability needs and propose relationships based on public contracts, without granting those units authority to activate relationships or invoke one another.

## Implemented

- Added `CapabilityNeed`, describing a consumer operation, required input fields, and purpose.
- Added `SelfOrganizationBroker`, which scans coordinator-published manifests and identifies provider operations whose outputs satisfy the requested input types.
- Added immutable proposals with proposer identity, source/target operation mapping, compatibility score, rationale, and lifecycle state (`pending`, `accepted`, `rejected`, `withdrawn`).
- Proposals do not create active relationships.
- Approval requires explicit `authorized=True`; acceptance re-runs coordinator contract validation before creating and activating the relation.
- Rejection and withdrawal leave coordinator relationships untouched.
- Stale providers/contracts are rejected at acceptance time.

## Design boundary

This is *assisted self-organization*, not autonomous trust. Units can suggest connections, but cannot authorize themselves, elevate permissions, or silently activate a relationship. Compatibility scoring is currently simple exact-type matching; it is not semantic reasoning or a trust score.

## Changed files

- `weavien/ofes/self_organization.py`
- `tests/ofes/test_self_organization.py`

## Validation

- Self-organization tests: 3 passed.
- OFES tests: 36 passed.
- Daily Templates / Knowledge / RAG tests: 16 passed.
- JavaScript tests: 62 passed.
- Full Python suite: 328 passed, 1 skipped, 1 failed, 57 subtests passed.

The sole full-suite failure is the known stale Direct Bridge generated HTML parity check: `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan` are present in `index.html` but absent from `public/bridge/main.html`. This is unrelated to OFES changes. The bridge bundle was not hand-edited.

## Not verified

- Windows GUI and packaged EXE.
- Real network/distributed discovery.
- Persistent registry, identity authentication, signed manifests, sandboxing, or cross-device authorization.
- Autonomous AI-generated proposals; this version only provides the protocol/API for proposals.

## Next step

Add policy-aware proposal review (allowlists, deny rules, permission ceilings, provider trust metadata) and a small visualization/API for pending proposals. Keep user approval mandatory for relationship activation.
