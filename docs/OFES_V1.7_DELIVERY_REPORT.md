# OFES v1.7 Delivery Report

Date: 2026-11-08

## Architecture changes

- Extended functional elements with capability declarations, element-level
  permissions, lifecycle controls and observable runtime state.
- Extended the existing metadata-only coordinator with contract matching,
  explicit authorization records, resume authorization and relation revisions.
- Extended the v1.6 composition engine with contract preflight, invocation IDs,
  serializable execution traces, partial failure traces and revision capture.
- Added `NestedCompositionElement`, which delegates to the original internal
  engine and relation graph. No member code or graph is copied.
- Added `OFESWorkbenchService` and `ofes.presentation/1.0`, including active
  units, topology, controls, outputs, relation states, execution state and errors.
- Added narrow `RuntimeBridge` / `NativeShellAPI` endpoints and upgraded the
  safe DOM renderer to dispatch actions and redraw Python state.
- Fixed the existing process-element NDJSON boundary to force UTF-8 in child
  Python processes on Windows.

## Existing interfaces reused

- `FunctionalElement`, `ElementManifest`, `OperationContract`
- `OFESCoordinator`, `RelationSpec`, `LocalEndpointDirectory`
- v1.6 `CompositionEngine`
- existing `RuntimeBridge` and pywebview `NativeShellAPI`
- existing Dynamic UI Renderer

No second plugin, file, document-index, or editor system was introduced.

## Changed files

- `app.py`
- `hosts/native_shell_api.py`
- `runtime/bridge.py`
- `weavien/interfaces/http_runtime.py`
- `weavien/ofes/__init__.py`
- `weavien/ofes/contracts.py`
- `weavien/ofes/coordinator.py`
- `weavien/ofes/element.py`
- `weavien/ofes/composition_engine.py`
- `weavien/ofes/process.py`
- `js/ofes/dynamic_ui_renderer.js`
- `js/ofes/dynamic_ui_renderer.css`
- `demos/ofes-gui-lab/index.html`
- `demos/ofes-gui-lab/lab.js`
- `demos/ofes-gui-lab/README.md`

## Added files

- `weavien/ofes/nested.py`
- `weavien/ofes/workbench.py`
- `tests/ofes/test_v17_architecture.py`
- `tests/test_ofes_host_bridge.py`
- `tests/ofes_workbench_renderer.test.mjs`
- `docs/OFES_V1.7_PYTHON_FIRST_ARCHITECTURE.md`
- `docs/OFES_V1.7_DELIVERY_REPORT.md`
- `OFES_V1.7_QUICKSTART.md`

## Validation

Focused suites cover relation authorization, compatibility matching, lifecycle,
permission enforcement, topology execution, partial failure traces, nested
composition, external detach integrity, Presentation state, host forwarding,
required-input disabling, and renderer action delegation.

The deterministic acceptance provider is explicitly identified as a local
fixture and does not claim real AI reasoning.

Real results:

- OFES Python suite: 53 passed.
- Full Python regression with the two documented non-product failures
  deselected: 344 passed, 3 skipped, 2 deselected, 57 subtests passed.
- Full Node suite: 66 passed.
- OFES lab route, host-only script contract and JavaScript syntax checks: passed.
- Deterministic end-to-end smoke run: passed with order
  `unit.knowledge -> unit.analysis -> unit.summary`.
- Python compilation of all changed runtime modules: passed.

## Known limitations

- The v1.7 visual lab requires the pywebview desktop host and is intentionally
  unavailable in browser-only and direct-bridge modes.
- The generated Direct Bridge assets predate three Daily Workbench elements.
  This is the pre-existing v1.6 recorded failure and needs the development-only
  `esbuild` dependency to regenerate.
- Symlink security regression coverage cannot execute on Windows accounts that
  lack the Create symbolic links privilege.
- A packaged Windows executable was not built or manually exercised.
- The visual lab was not manually exercised in a live WebView2 window; its
  route, host contract, renderer, and end-to-end Python flow were automated.

## Original-feature impact and rollback

OFES remains additive. No CodeMirror, Markdown source, file operation,
DocumentAPI, Daily Workbench, template, knowledge, PluginRuntime or
ContentRegistry behavior was replaced.

Rollback requires restoring the changed files from the v1.6 ZIP and removing
the added files. There is no persisted schema or user-document migration.
