# Cleanup 15 — Runtime Serviceization and Template Editor Repair

## Scope

This pass implements the first Python backend-serviceization stage and repairs
the native template editor blank-page regression. It preserves the existing
DocumentProtocol, PluginRuntime, CM6, workspace, knowledge, export and OFES
boundaries.

## Runtime service split

`runtime/bridge.py` was reduced from **930 lines to 324 lines** and is now a
composition facade plus AI request coordination and the shared `_safe` helper.
Feature implementations live in:

```text
runtime/services/
  __init__.py
  events.py       # bounded event queue, AI delta coalescing, polling
  files.py        # file, workspace, recent-file, search and image operations
  daily.py        # Daily template/plan/record bridge methods
  ofes.py         # OFES presentation, capability and collaboration methods
  host.py         # settings and export delegates
  file_sync.py    # Python external-file watcher and renderer state handshake
```

`RuntimeBridge` inherits these domain mixins. Public bridge methods and their
signatures remain unchanged, so JS clients, pywebview adapters and tests keep
the same protocol.

## External file sync moved to Python

- Removed `js/shell/external_file_sync.js`.
- Added `runtime/services/file_sync.py` with:
  - `ExternalFileSyncService` background daemon;
  - stable-signature debounce and side-effect-free reads;
  - missing-file and dirty-document conflict events;
  - guarded `document_reload_external` calls;
  - a renderer-state handshake (`file_sync_state`) so uncommitted CodeMirror
    journal edits are never overwritten.
- `app.py` binds the existing `DocumentProtocolAPI`, starts the watcher in the
  real process entrypoint, and stops it in `finally`.
- `js/main.js` now only reports active-document dirty state and reacts to
  `file:externalChanged`, `file:externalReloaded`, `file:externalConflict`, and
  `file:externalMissing` events.

## Template editor blank-page repair

Root cause: the shared `css/ai.css` writing-first rule hid every
`.ai-template-manager` with `display:none !important`. The standalone template
window correctly mounted its DOM, but the global rule overrode the inline
`display:flex` rule. A real pywebview probe showed a non-zero root/manager DOM
with computed `display:none`.

Fixes:

- Scoped the hide rule to the main AI panel:
  `.ai-panel .ai-template-manager`.
- Added a standalone-window override:
  `.wv-standalone .ai-template-manager{display:flex !important}`.
- Hardened `js/shell/standalone_appearance.js`: missing `matchMedia`, older
  media-query listeners, or unavailable body nodes can no longer abort the
  template editor module during dependency evaluation.
- Added a source-page error boundary that renders a visible failure message
  instead of a blank page.
- Added a static `#template-root` height fallback.
- `openTemplateEditor()` now returns `false` on a real open failure so the AI
  dialog can fall back to its inline template manager.
- Generated `public/bridge/templates.html` and its gzip bundle were rebuilt;
  the template manager mounts successfully in the generated bundle smoke test.

## Other Python ownership

- AI configuration defaults are produced by `AIService.config_snapshot()` and
  consumed by the shell. The duplicate JS defaults table was removed.
- Settings, export, workspace/file, Daily and OFES bridge logic now live in
  Python service modules rather than the transport facade.

## Metrics

Product-source metrics include JS, product Python and `app.py`; they exclude
docs, tests, generated bridge assets, caches and vendored resources.

| Area | Cleanup 14 | Cleanup 15 | Delta |
|---|---:|---:|---:|
| Product source files | 205 | 211 | +6 |
| Product source lines | 42,568 | 42,728 | +160 |
| JS files / lines | 49 / 14,537 | **48 / 14,432** | -1 / -105 |
| Python files / lines | 155 / 27,700 | **162 / 27,962** | +7 / +262 |
| `runtime/bridge.py` | 930 | **324** | **-606** |
| `js/main.js` | 1,081 | 1,105 | +24 |
| `app.py` | 331 | 334 | +3 |

The line increase is the deliberate cost of moving the watcher and bridge
domains into isolated Python services. Against the original pre-cleanup
baseline, the source remains smaller: **225 → 211 files** and
**43,012 → 42,728 lines** (**-14 files, -284 lines**), while the transport
facade is one tenth of its former size per domain ownership.

## Verification

- Python: 540 passed, 3 skipped, 59 subtests passed.
  - Two pre-existing stale CSS tests remain: they read removed/merged
    `css/workbench_finish.css` and `css/product.css`.
- Node: 111 passed, 0 failed. `visual_contract.test.cjs` is unrun because the
  optional `playwright` package is unavailable.
- JS syntax and Python compile checks passed.
- Direct Bridge verifier: 13/13 checks passed after regenerating assets.
- Real pywebview probe: `.ai-template-manager` computed `display:flex` and
  non-zero rect; generated template bundle smoke test also mounts it with no
  console errors.
- New targeted checks: `tests/test_cleanup15_runtime_serviceization.py`.
- Windows WebView visual/manual acceptance beyond the focused pywebview DOM probe
  was not performed in this automated session.
