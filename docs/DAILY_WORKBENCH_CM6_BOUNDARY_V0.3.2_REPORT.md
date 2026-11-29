# Weavien 2.0 — Daily Workbench CM6 Boundary v0.3.2

Date: 2026-11-07
Base: OFES v0.3.1 Daily Template CM6 integration.

## Corrected UI boundary
- Removed the Markdown source textarea and its save button from the Daily Workbench homepage.
- Homepage now shows the daily intention and a short, read-only plan summary.
- The intention remains a small plain-text prompt; it is not a Markdown editor.
- Full daily plan content is opened as a dated Markdown file through the existing main-editor document-opening flow.
- The main editor / CodeMirror 6 is the only editing surface for the full daily plan and templates.
- Template application updates the daily plan state; the homepage summary refreshes without rendering raw Markdown source.

## Daily plan storage
- Added `DailyTemplateService.write_daily_plan()` to store daily records as ordinary Markdown files under the app's user-data `templates/daily/records/` directory.
- Added `RuntimeBridge.daily_plan_open()` and `NativeShellAPI.daily_plan_open()`; the host emits `daily:planEditRequested`.
- Main shell handles that event through existing `workspaceFiles.openPath()` / `openDocument()` so CM6 and existing save behavior remain authoritative.
- Existing Settings-based daily state is retained for migration/backward compatibility and daily metadata. The dated Markdown file is the editable record opened in CM6.

## Changed files
- `index.html`
- `js/daily/daily_workbench.js`
- `js/main.js`
- `runtime/daily_templates.py`
- `runtime/bridge.py`
- `hosts/native_shell_api.py`
- `tests/test_daily_templates.py`

## Tests
- Python syntax compilation: passed.
- `node --check js/main.js`: passed.
- `node --check js/daily/daily_workbench.js`: passed.
- Daily Workbench JavaScript tests: 29 passed after rewriting legacy textarea assertions to verify read-only summary and CM6 open flow.
- Full Python suite: 307 passed, 1 skipped, 1 failed. The sole remaining failure is the direct-bridge generated-HTML ID parity test: `public/bridge/main.html` and `public/bridge/main.js.gz` are generated assets and need regeneration with esbuild.
- Full JavaScript suite: pending rerun after the test update; the previous 62-test run had 57 passed and 5 legacy Daily Workbench assertions, now rewritten.
- Python syntax compilation and `node --check` for changed JS files: passed.


## Not yet verified
- Windows GUI regression is still required.
- Confirm daily plan opens as a main-editor tab, editing/saving works, and reopening reflects saved content.
- Confirm template application updates the summary and the Markdown file opened from the homepage.
- Direct-bridge generated assets were not rebuilt because esbuild is not installed in the build environment; an attempted dependency install did not complete. Do not use this candidate in direct-bridge mode until `node tools/build_bridge_assets.cjs` is run in the project build environment.
- No PyInstaller EXE rebuilt in this iteration.
