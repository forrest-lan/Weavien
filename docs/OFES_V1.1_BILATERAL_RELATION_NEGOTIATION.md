# OFES v1.1 — Bilateral Relationship Negotiation

Date: 2026-11-07
Base: Weavien 2.0 OFES v1.0 Self-Organization.

## Objective

Strengthen unit-originated capability proposals so that a consumer cannot unilaterally establish a relationship with a provider. Relationship formation now has three distinct gates: consumer proposal, provider consent, and explicit user/host authorization.

## Changes

- Capability needs may only be proposed by the declared consumer identity.
- Providers receive proposals addressed to their own element identity and may accept or decline.
- Provider consent records acceptance but does not create or activate a coordinator relationship.
- Final activation still requires explicit authorization.
- Acceptance re-runs coordinator contract validation, so stale proposals cannot activate after a provider disappears or changes its contract.
- Rejected and withdrawn proposals remain non-relationships.

## Changed files

- `weavien/ofes/self_organization.py`
- `tests/ofes/test_self_organization.py`

## Validation

- Self-organization tests: 5 passed.
- OFES suite: 38 passed.
- Daily Templates / Knowledge / RAG targeted tests: 16 passed.
- JavaScript suite: 62 passed.
- Full Python suite: 330 passed, 1 skipped, 1 failed, 57 subtests passed.
- Python compileall: passed.

## Known failure

The sole full-suite failure remains `tests/test_direct_bridge.py::test_generated_bridge_contains_current_workbench_and_knowledge_shell`: generated `public/bridge/main.html` is stale and lacks `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan`. This is unrelated to the self-organization changes. Regenerate the Direct Bridge assets using the project's normal build environment with esbuild before release.

## Boundaries

This is local, in-memory negotiation metadata. It does not yet provide distributed identities, cryptographic signatures, remote trust, persistence, semantic matching, or autonomous activation. Provider consent and user authorization are separate; no AI-generated proposal can bypass either gate.
