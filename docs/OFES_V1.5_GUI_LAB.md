# OFES v1.5 — Standalone Dynamic Workspace GUI Lab

Date: 2026-11-08
Base: Weavien 2.0 OFES v1.4 Relation-Driven Workspace.

## Goal

Provide a hands-on GUI experiment for relation-driven composed workspaces without modifying the Weavien main window.

## Deliverables

- `demos/ofes-gui-lab/index.html`: standalone browser host.
- `demos/ofes-gui-lab/lab.js`: three independent demo units (Knowledge, AI Analysis, Knowledge Summary), relation toggles, composition rebuild, and sample relation-driven dataflow.
- `demos/ofes-gui-lab/lab.css`: responsive experiment layout.
- `demos/ofes-gui-lab/README.md`: run and acceptance instructions.
- Reuses `js/ofes/dynamic_ui_renderer.js` (`mountComposition` and `mountElement`) rather than implementing a second renderer.

## Manual GUI acceptance

Run from the extracted project root:

`python -m http.server 8765`

Open `http://127.0.0.1:8765/demos/ofes-gui-lab/`.

Expected:
1. Initial relation graph shows Knowledge -> AI Analysis -> Knowledge Summary.
2. Submitting a research topic in Knowledge displays sample sources, then propagates them through active relations to AI Analysis and Knowledge Summary.
3. Disconnecting Knowledge -> AI removes Knowledge from the composed workspace while the other active relation keeps AI Analysis and Knowledge Summary visible.
4. Reconnecting restores Knowledge.
5. Disconnecting AI -> Summary removes Summary from the composed workspace.
6. Clearing all relations empties the composed workspace while all three independent units remain online in the left panel.
7. Reset restores the initial topology.

## Validation performed

- OFES Python suite: 44 passed.
- Daily Templates / Knowledge / RAG suite: 16 passed.
- JavaScript suite: 62 passed.
- Python compileall: passed in the preceding v1.4 validation.
- Full Python suite: 336 passed, 1 skipped, 1 failed. The known failure is the unrelated Direct Bridge generated HTML parity assertion for `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan`.
- Browser automation could not be run in this environment because the Playwright Chromium executable is not installed. Therefore actual browser rendering and click-through still require GUI acceptance on the user's machine.

## Scope and limitations

- The demo providers return simulated research data; no real Knowledge, RAG, or AI provider is connected.
- This is a browser-hosted proof of concept, not an integration into the Weavien desktop window.
- The host demonstrates the sample pipeline and explicit relationship mapping; it is not a general workflow engine.
- No changes were made to CodeMirror 6, the main Weavien UI, Daily Workbench, or Markdown persistence.


## v1.5.2 follow-up

Fixed the demo host's three presentation specs to include `kind: "element"`, required by the shared renderer validator. This addresses the observed `invalid_dynamic_ui_spec` GUI failure.
