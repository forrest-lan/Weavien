# OFES v1.3 — Dynamic UI Renderer experiment

## Goal
Turn host-validated PresentationManifest view models into real browser DOM controls without allowing provider-supplied executable markup or scripts.

## Added
- `js/ofes/dynamic_ui_renderer.js`: safe DOM renderer with an allow-list of input/output types, form-to-operation invocation, output rendering via `textContent`, active-workspace mounting, and deterministic teardown.
- `js/ofes/dynamic_ui_renderer.css`: minimal theme-inheriting presentation styles.
- `tests/dynamic_ui_renderer.test.mjs`: valid mount/invoke/render, unknown control rejection, active workspace filtering and teardown.

## Contract and safety boundaries
- Renderer accepts declarative view models, not HTML strings or executable code.
- The host supplies the `invoke(operationId, payload)` callback; the renderer does not gain direct access to providers, files, editor internals, or permissions.
- Existing host/OFES operation authorization and contract validation remain authoritative.
- Output is rendered as text, including Markdown/source-list/table/JSON fallback representations; this experiment does not execute Markdown HTML or provide rich Markdown rendering.
- Only active element IDs with matching trusted presentation specs are mounted.
- `destroy()` removes generated DOM. Host must call it when the relationship/workspace is dissolved.

## Validation
- OFES + Daily Templates/Knowledge/RAG targeted Python tests: 58 passed.
- JavaScript tests (`*.test.cjs` and `*.test.mjs`): 65 passed.
- Full Python suite: 334 passed, 1 skipped, 1 failed (known stale Direct Bridge generated HTML parity: three Daily Workbench IDs missing from `public/bridge/main.html`).
- Node syntax check: passed.

## Not yet done / limitations
- Not wired into Weavien's production shell or a user-facing GUI entry point.
- No Windows GUI/manual test was performed.
- No rich Markdown renderer, streaming output, accessibility audit, responsive layout review, or persisted user layout.
- No dynamic relationship event subscription yet; host currently passes a workspace snapshot and explicitly tears down the mount.

## Architecture impact
No CodeMirror 6 code, editor authority, document source-of-truth, existing daily workbench, templates, or knowledge services were changed. This is an additive isolated renderer experiment.
