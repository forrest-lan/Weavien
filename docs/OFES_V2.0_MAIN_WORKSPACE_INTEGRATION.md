# Weavien 2.0 — OFES Main Workspace Integration

Date: 2026-11-08
Base: `Weavien-2.0-OFES-v1.9-Runtime-Convergence-flat.zip`

## User-visible result

- Added a first-class `动态工作空间` entry to the Weavien main header.
- The workspace is an application-level view inside `#app-main`, not a document tab and not the standalone diagnostic lab.
- Opening it dismisses the Daily Workbench through the existing state transition; closing returns to the editor without changing document/editor state.
- The view obtains its Presentation from the Python host through `ofes_presentation`.
- It displays autonomous capability units, availability, outputs, execution progress, data sources and transfer information.
- It exposes relation matching, explicit authorization, suspend, resume and dissolve actions. All actions are forwarded to Python.
- Document Writer registration is available as an explicit action; it is not silently installed or granted additional write permission.

## Architecture boundaries

- Python OFES remains authoritative for discovery, capability matching, relationship state, authorization and composition execution.
- JavaScript only mounts the validated Presentation and forwards user actions.
- Existing `RuntimeBridge` and `NativeShellAPI` methods are reused.
- Existing `RagBridge`, `AIService` and `FileSystemService` adapters are reused.
- PluginRuntime continues to own plugin lifecycle.
- DocumentAPI and CodeMirror 6 remain authoritative for document/editor behavior.
- Saving generated documents still requires the explicit confirmation already enforced by the Python capability.
- No new database or persisted composition schema was introduced.

## Changed files

- `index.html`
- `css/daily_workbench.css` (OFES view styling appended; uses existing theme tokens)
- `js/main.js`
- `js/ofes/ofes_workspace.js` (new main-window controller)
- `js/ofes/dynamic_ui_renderer.js`
- `tests/ofes_workbench_renderer.test.mjs`
- `tests/ofes_main_workspace.test.mjs` (new)

## Validation

- `node --check js/main.js`: passed.
- `node --check js/ofes/ofes_workspace.js`: passed.
- Full Node tests: 69 passed.
- Python compileall: passed.
- Python full suite excluding the known stale generated Direct Bridge test file: 345 passed, 1 skipped, 57 subtests passed.
- Full Python suite: 353 passed, 1 skipped, 1 failed, 57 subtests passed. The sole failure is the known generated Direct Bridge asset parity test; it now additionally reports the new OFES entry IDs as absent from stale `public/bridge/main.html`. The existing generated Direct Bridge assets were not rebuilt because `esbuild` is not installed in this environment. Rebuild them in the normal project environment using `node tools/build_bridge_assets.cjs` after installing the development-only `esbuild` dependency, then rerun `tests/test_direct_bridge.py` and the full suite.
- No WebView2 GUI or Windows executable was available for manual verification in this environment.

## Manual Windows acceptance

1. Start Weavien in the normal HTTP transport and click the new network-shaped header icon (tooltip: 动态工作空间).
2. Confirm the workspace opens over the application content and no document tab is created.
3. Confirm Knowledge, AI Analysis and Knowledge Summary render with Python-reported readiness.
4. Click `寻找兼容关系`; authorize a proposed relation explicitly.
5. Suspend, resume and dissolve a relation; confirm the Python-reported state changes.
6. Register Document Writer and confirm it appears as another independent unit.
7. Close the view and confirm the current document, selection, cursor and editor state remain unchanged.
8. Reopen Daily Workbench and verify its existing workflow is unaffected.

## Known limitations

- Real local-model inference remains dependent on the user's AI Provider configuration.
- The main workspace currently hosts the OFES real-capability workbench as the first native composition. It is not yet a universal drag-and-drop builder for every Weavien plugin.
- Direct Bridge generated assets need the normal esbuild regeneration step before this UI is available in `--transport bridge` mode.
