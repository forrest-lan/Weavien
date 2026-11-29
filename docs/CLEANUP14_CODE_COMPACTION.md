# Cleanup 14 — Second Compaction Pass

## Scope

This pass continues the code reduction from Cleanup 13. It removes unused
helpers and legacy forwarding methods, folds remaining same-feature modules
into their owner, and centralizes repeated behavior tables. It excludes
generated bridge assets, vendored dependencies, documentation, tests, caches,
and the packed `weavien_core.md` snapshot from source metrics.

## Metrics

Product source: `js/**/*.{js,mjs,cjs}`, Python under `weavien/`, `services/`,
`runtime/`, `hosts/`, `tools/`, plus `app.py`.

| Area | Cleanup 13 | Cleanup 14 | Delta |
|---|---:|---:|---:|
| Product source files | 211 | 205 | -6 |
| Product source lines | 42,995 | 42,568 | -427 |
| JS source files | 55 | 49 | -6 |
| JS source lines | 14,697 | 14,537 | -160 |
| Python product lines | 27,967 | 27,700 | -267 |
| `runtime/bridge.py` | 985 | 930 | -55 |
| `services/ai/model_service.py` | 491 | 412 | -79 |
| `js/main.js` | 1,085 | 1,081 | -4 |
| `app.py` | 331 | 331 | 0 |

Against the original pre-cleanup baseline: **225 → 205 files** and
**43,012 → 42,568 lines** (**-20 files, -444 lines**).

## Consolidation

- AI model settings moved into `js/shell/ai_dialog.js`; one AI shell module now
  owns chat, template manager, settings, and model configuration.
- Host connection and polling clients are one module:
  `js/host/direct_bridge_client.js`.
- Native menu history, keyboard shortcuts, history menu, format commands, and
  editor mutation commands are together in `js/shell/format_commands.js`.
- The Markdown editor provider factory now lives with the CM adapter in
  `js/editor/cm/editor_client.js`.
- Print and export actions are together in `js/shell/markdown_printer.js`.
- CodeMirror configuration tokens, theme, paste normalization, and search
  localization are together in `js/editor/cm/cm_config_api.js`.
- Markdown presentation behavior is data-driven through shared
  `REVEAL_VIEW`, `TEMP_VIEW`, `TASK_TOGGLE`, and `DECORATE` definitions.
- File-dialog adapters share one `_choose` implementation.
- External knowledge folder/file registration shares one `_register_external`
  implementation.
- AI configuration defaults are Python-owned. `AIService.config_snapshot()` now
  returns `defaults`, and the AI settings dialog consumes that snapshot instead
  of keeping a duplicate `WEAVIEN_AI_DEFAULTS` table in JavaScript.

## Dead and invalid code removed

- Removed unreferenced JS helpers: daily template reader, table
  `setAllAlignments`, dead projection equality, and dead formatting-normalization
  path.
- Removed unused `mountComposition`.
- Removed legacy bridge/NativeShellAPI/`AIService` one-shot and stream methods
  with no in-tree callers; current UI uses `ai_stream_task` and template CRUD.
- Removed unreferenced Python helpers in the DOCX exporter, Markdown syntax,
  local knowledge, theme tokens, and local provider.
- Removed unused imports and the unused export registry `has` method.

## Verification

- Python: 535 passed, 3 skipped, 59 subtests passed.
  - Two pre-existing failures remain: stale tests read merged/removed
    `css/workbench_finish.css` and `css/product.css`.
- Node: 110 passed, 0 failed. `visual_contract.test.cjs` remains unrun because
  the optional `playwright` package is unavailable.
- JS syntax: all 49 JS/MJS/CJS files passed `node --check`.
- Python compile check passed.
- `public/bridge` was regenerated and `tools/verify_bridge_assets.py` passed all
  13 checks.
- Product source remains Python-majority: 27,700 Python lines (65.1%) vs 14,537
  JavaScript lines (34.2%).
- No Windows GUI/manual acceptance was performed in this pass.

## Preserved boundaries

- CM6 remains the only editor authority for selection, scroll, measurement,
  history, IME, and transactions.
- File-first Source, DocumentProtocol revision guards, PluginRuntime lifecycle,
  workspace/knowledge separations, AI proposal confirmation, export algorithms,
  official pagination, and OFES research entrypoints are unchanged.
