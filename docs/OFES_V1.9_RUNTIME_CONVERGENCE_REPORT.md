# Weavien 2.0 — OFES v1.9 Runtime Convergence

Date: 2026-11-08
Base: `Weavien-2.0-OFES-v1.8-Real-Capability-flat.zip`

## Scope

This is the first safe main-application integration step. The existing Weavien adapter runtime and the v1.8 real-capability workbench now share the same host-owned OFES coordinator, endpoint directory, element registry and capability registry when initialized by `app.py`.

The standalone OFES GUI lab remains available as a diagnostic surface. This release does not yet add a permanent main-window workspace entry or replace any existing page.

## Changes

- `build_real_workbench(..., runtime=...)` accepts the existing `WeavienOFESRuntime`.
- The three real capability units (`unit.knowledge`, `unit.analysis`, `unit.summary`) register into the existing host runtime registries and endpoint directory.
- Dynamically registered `unit.document-writer` is added to the same endpoint, element and capability registries.
- The workbench uses a scoped coordinator view over the shared authoritative coordinator. Relation records are shared, while graph reads/topology are limited to the workbench's own member units. This prevents unrelated legacy application compositions from leaking into the workbench's topology or execution plan.
- The workbench reuses the host runtime's shared endpoint directory and existing storage service adapter; no new file-operation implementation was introduced.
- `app.py` passes `api.ofes_runtime` into `build_real_workbench` before binding the workbench to `RuntimeBridge`.

## Architecture boundary retained

- PluginRuntime still owns plugin installation, activation and lifecycle.
- DocumentAPI and CM6 remain authoritative for document/editor behavior.
- FileSystemService remains the only file-operation implementation.
- RAG and AI continue to use existing Weavien services.
- JavaScript remains a renderer and action forwarder; it does not decide relationships or execution topology.
- User authorization and confirmed file writes remain separate permissions.

## Validation

- OFES and host bridge tests: 61 passed.
- Full Python suite excluding one known stale generated Direct Bridge asset test: 353 passed, 1 skipped, 1 deselected, 57 subtests passed.
- The excluded test is `tests/test_direct_bridge.py::test_generated_bridge_contains_current_workbench_and_knowledge_shell`; it fails because `public/bridge/main.html` lacks the existing source IDs `daily-open-plan`, `daily-plan-summary`, and `daily-intention-summary`. This predates the runtime convergence change and requires rebuilding generated bridge assets with the project's normal `esbuild` environment.
- Node suite: 66 passed.
- Changed Python modules compile successfully.

## Not yet delivered / not verified

- No permanent OFES workspace entry has been added to the Weavien main GUI.
- No WebView2 GUI or packaged Windows EXE test was run in this environment.
- Real local-model inference remains unavailable until the user's AI Provider is configured.
- Runtime convergence is in-process; cross-process OFES units and persisted workspace compositions are not part of this step.

## Rollback

Restore the untouched v1.8 ZIP. This change introduces no user-data or persisted-schema migration.
