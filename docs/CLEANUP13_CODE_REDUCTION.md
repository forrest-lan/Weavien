# Cleanup 13 — Staged Code Reduction

## Scope

This pass reduces duplicate runtime implementations, removes one-line module
detours, and moves coordinator details out of the two startup entry files. It
does not change CM6 ownership, document transactions, plugin lifecycles,
workspace/knowledge data, export algorithms, AI prompts, or OFES research code.

## Recorded source changes

Counts are physical lines in product source only: `js/**/*.{js,mjs,cjs}`,
product Python under `weavien/`, `services/`, `runtime/`, `hosts/`, `tools/`,
plus `app.py`. Generated bridge assets, vendored files, docs, caches, and tests
are excluded.

| Area | Before | After | Delta |
|---|---:|---:|---:|
| Product source files | 225 | 211 | -14 |
| Product source lines | 43,012 | 42,995 | -17 |
| `js/main.js` | 1,244 | 1,085 | -159 |
| `app.py` | 339 | 331 | -8 |
| JS source files | 65 | 55 | -10 |
| Python product files | 159 | 155 | -4 |

The entry-size reduction is larger than the total-line reduction because the
extracted coordinators and shared helpers are real owned modules rather than
inline details. Total product source still shrank by removing duplicate and
forwarding modules at the same time.

## Stage 1 — Remove thin forwards and duplicate adapters

- Renderer extension exposure now lives beside `RenderRegistry` in
  `js/render/registry.js`; the standalone `js/api/renderer_extensions.js`
  adapter and its unused wrapper class were removed.
- The Word importer alias is declared directly by `services.importer`, instead
  of routing through the four-line `services/importer/word.py`.
- `OfficialDocumentService` now lives in `services.official` beside its checker
  import; `services/official/service.py` was removed.
- Markdown/Org plugin factories now live in their extension package
  `__init__` modules, removing two single-purpose `plugin.py` files.
- `app.build_export_plugin` was a pass-through with no in-tree caller. The
  composition root now calls the product-plugin factory directly.
- `js/shell/history_commands.js` and `js/shell/search_commands.js` were folded
  into their functional owners: `format_commands.js` and `folder_search.js`.
- `document_layout.js` was folded into the existing shell geometry owner,
  `pane_resizer.js`.
- `theme_controller.js` and `inline_content.js` were folded into their only
  consumers, `settings_dialog.js` and `table_renderer.js`.

## Stage 2 — Reduce entry-file detail

- External-file polling moved from `js/main.js` to
  `js/shell/external_file_sync.js`. The coordinator receives explicit getters
  and callbacks for active document, dirty state, snapshot updates, tab refresh,
  and status reporting; it does not import the Workbench entry.
- Shell keyboard shortcuts moved into the existing command module
  `js/shell/format_commands.js`.
- Repeated manual-open flows for Markdown help, AI help, and example documents
  now use one `openEditorText` / `openApplicationDocument` path in the menu
  composition.
- The format menu is data-driven through one `command(...)` helper instead of
  repeating the same action closure for every command.
- `main.js` retains the Workbench wiring and stable test-facing shell contracts;
  it no longer owns polling implementation details.

## Stage 3 — Consolidate feature clusters

- Four Mermaid modules (`mermaid_renderer`, `mermaid_editor_renderer`,
  `mermaid_offline_engine`, `mermaid_frame_sizing`) are now one
  `js/render/mermaid.js` boundary. It owns validation, offline loading,
  sandboxed frame sizing, source fallback, and the editor renderer.
- CodeMirror theme, paste normalization, and search localization were folded
  into `js/editor/cm/cm_config_api.js`, the existing configuration boundary.
- `normalizeRange`/`mapRange` now live in
  `js/editor/cm/range_utils.js`, shared by the WorkingJournal and render backend
  with explicit ChangeSet boundary affinity.
- `basename` has one canonical implementation in
  `js/shell/workspace_files_panel.js`; export naming uses it with an explicit
  fallback.
- Unused imports were removed from touched Python modules.

## Behavior evidence

- Python: 534 passed, 3 skipped, 59 subtests passed. The only two failures are
  pre-existing stale tests that read removed/merged CSS files
  (`css/workbench_finish.css`, `css/product.css`); their rules live in
  `css/theme_visuals.css` and generated bridge assets.
- Node: 109 passed; the only unrun file is `visual_contract.test.cjs`,
  which requires the unavailable optional `playwright` package.
- New targeted checks:
  - `tests/test_cleanup13_code_reduction.py` verifies public import paths,
    feature-owner exports, and absence of the removed forwarding modules.
  - `tests/code_reduction_contracts.test.cjs` verifies shared range mapping,
    renderer extension exposure, and external-file polling delegation.

## Not changed

- No CM6 selection, scroll, measurement, history, IME, or transaction logic.
- No Source persistence, plugin runtime, knowledge index, AI, export algorithm,
  official pagination, or OFES implementation changes.
- `public/bridge` was regenerated with the updated source graph; the Direct
  Bridge verifier passed all 13 checks.
- Windows GUI/manual interaction was not exercised in this automated pass.
