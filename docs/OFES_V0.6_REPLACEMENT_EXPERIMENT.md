# OFES v0.6 — Replaceable Functional Element Experiment

Date: 2026-11-07
Base: OFES v0.5 Knowledge-to-Daily-Plan composition.

## Objective

Replace the Knowledge implementation while preserving the composition, its public element identity, operation contract, Daily Templates implementation, and AI implementation.

## Changes

- `OFESCoordinator.replace_manifest()` updates an existing element's public manifest only when the element ID and every operation's input/output/permission contract remain identical.
- `WeavienOFESRuntime.replace_element()` requires explicit authorization, validates contract compatibility, detaches the previous endpoint, swaps the registry/endpoint implementation, updates the public manifest, and reactivates suspended relationships.
- Failed swaps attempt to restore the prior implementation.
- Runtime references (`knowledge`, `daily_templates`, `ai`, etc.) are updated to the replacement where applicable.
- Added tests for replacement with a different provider returning an external `memory://` source, unchanged composition execution, preserved template behavior, and independent operation after dissolution.
- Added negative tests for missing authorization and contract drift.

## Validation

- OFES tests: 19 passed.
- Daily Templates / Knowledge / RAG targeted tests: 16 passed.
- JavaScript tests: 62 passed.
- Full Python suite: 311 passed, 1 skipped, 1 failed, 57 subtests passed.
- Python syntax compilation: passed.

The one full-suite failure remains the known stale Direct Bridge generated HTML parity issue: `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan` are absent from `public/bridge/main.html`. The official generator `tools/build_bridge_assets.cjs` requires esbuild, unavailable in this environment. Generated assets were not manually edited.

## Experiment conclusion

The same composition object successfully ran before and after replacing `weavien.knowledge` with a different implementation using the same manifest contract. It received the alternative provider's `memory://` source without changing the composition definition, Daily Templates, or AI implementation.

This validates local implementation substitutability at the functional-element boundary. It does not yet validate remote/distributed providers, process isolation, authentication, transport failure recovery, or Windows GUI packaging.
