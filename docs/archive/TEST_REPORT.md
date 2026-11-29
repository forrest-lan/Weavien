# Architecture 11 Test Report

## Automated verification

Baseline before migration:

- `python -m pytest -q`: 72 passed, 1 skipped, 37 subtests passed.

Architecture tests cover:

- headless Source commit, atomic checkpoint, and reload;
- unified content-bundle install/activate/deactivate/reactivate/dispose;
- minimal command and UI contribution without Kernel/Runtime/Shell edits;
- activation exception rollback and contribution cleanup;
- absence of concrete pywebview/CodeMirror imports in Knowledge Core.

Final automated results:

- `python -m pytest -q`: 77 passed, 1 skipped, 37 subtests passed.
- `python -m pytest -q tests/test_architecture11.py`: 5 passed.
- `node --check js/main.js` and the knowledge panel module: passed.
- `python -m compileall`: passed.
- Flat ZIP inventory validation: passed (required sources/reports present; caches,
  bytecode, databases, `.git`, user knowledge data, and nested ZIPs absent).

The existing skipped test is reported as skipped, not passed.

## Manual Windows GUI acceptance still required

- CodeMirror IME input, cursor/selection, undo/redo, and rapid tab switching;
- close-other-tabs and unsaved-content prompts;
- Markdown, Mermaid, math, mind-map, table, image, and official-document preview;
- official-document pagination/print/export and native save dialogs;
- AI streaming/cancellation and knowledge citations;
- knowledge folder picker, background progress, cancellation, disable/re-enable;
- plugin panel close/reopen and enable/disable from the Help menu.


## Architecture 11.1 startup hotfix verification (2026-10-23)

- Fixed `app.build_application()` returning a removed `extensions` local; it now returns `content_registry`.
- Added `tests/test_application_composition.py` to invoke the actual application composition root in an isolated Python subprocess with temporary user data, asserting that core/parser/protocol setup succeeds.
- Reran complete suite: `81 passed, 1 skipped, 37 subtests passed`.
- Native Windows GUI was not exercised in this environment; the earlier `conda activate baseconda activate base` shell error is not part of this Python NameError.
