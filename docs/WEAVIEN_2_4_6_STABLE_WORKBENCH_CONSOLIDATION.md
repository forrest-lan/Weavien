# Weavien 2.4.6 — Stable Workbench Consolidation

## Scope and architecture

This release consolidates the stable writing workbench on the 2.4.5 baseline. It does not introduce a second editor, file service, plugin runtime, RAG database, or document index. CodeMirror 6 remains the only editor authority; original files remain the only content source; `DocumentAPI`, Editor Bridge, `FormatParserRouter`, `PluginRuntime`, and `ContentRegistry` retain their existing ownership.

Ordinary `python app.py` startup now leaves OFES uninitialized and exposes no OFES entry, tab, overlay, or collaboration selector. The OFES source, tests, documentation, and explicit `--ofes-lab` / `--ofes-workbench` research entrypoints remain intact.

## Workspace and Knowledge relationship

Workspace owns file organization, the selected workspace identity, reads/writes, lifecycle, configuration, and user authorization. A stable workspace UUID and Knowledge inclusion policy live in `.weavien/workspace.json` beside the workspace, so the identity follows a folder rename or move without placing document content in configuration.

Knowledge owns its source registry, parsing, chunking, indexes, incremental synchronization, retrieval, scores, citations, and source/index status. The selected Workspace is registered as one default source only when its policy permits it. Knowledge reads authorized Workspace files through the existing `NoteSpaceProvider`; it never takes over file management. External folders and files require explicit source registration and remain unchanged by indexing or index deletion.

Workspace note synchronization reuses the existing note index and removes stale rows after file deletion or workspace switching. External-folder reindexing now also removes stale index rows after a successful complete scan. A failed or cancelled scan does not prune the previous index, and no source file is deleted.

## AI execution paths

Ordinary rewrite, continuation, review, templates, selection context, copy, preview replacement, replacement, and insertion continue through the existing streaming `AIService` path without mandatory tools.

Deep retrieval uses the separate read-only `AgentRunner` path:

1. The host advertises only allowed, side-effect-free `PluginRuntime` tools for the selected retrieval scope.
2. `PluginRuntime.invoke_tool` validates JSON arguments, capability grants, confirmation rules, document bindings, timeouts, and tool availability.
3. Native model tool calls execute through that dispatcher and return real tool payloads.
4. When a local model emits prose instead of any tool call, the trusted host performs one bounded pass over the same authorized read-only search tools. It does not fabricate a model `tool_call`.
5. Only citations with a real path and non-empty source snippet are accepted. Citation IDs are reassigned by the host, and model citation markers are checked against that set.
6. Empty evidence returns `no_match` without a second answer-generation request. Tool/index failures remain failures and are not reported as no-match or success.
7. The recovery path permits at most one host retrieval pass and one evidence-grounded model completion; existing Agent round limits remain enforced.

## Direct Bridge and stable UI

`public/bridge` was regenerated from `index.html` and the current JavaScript source with the project builder `tools/build_bridge_assets.cjs` and esbuild. Generated gzip bundles were not hand-edited. The verifier now checks the stable contract: current element IDs, menus, version, AI/Knowledge/Daily markers, readable gzip, no external entry scripts, and absence of executable OFES UI/runtime markers.

The Daily Workbench remains a closable content-column tab. It does not replace the current Markdown document, consume either sidebar, or rebuild CodeMirror state. The AI assistant remains available from the stable shell.

## Verification

- Full Python suite: 518 passed, 4 skipped, 57 subtests passed.
- Full Node suite: 85 passed, 0 failed.
- Read-only Agent, Citation, no-match, Knowledge, Workspace registry, and incremental folder scenarios: 27 targeted tests passed; an additional combined acceptance run passed 24 tests.
- Standalone Knowledge acceptance with real temporary files and SQLite/FTS: 10 passed, including `weavien是什么`, normal no-match, original-file Citation validation, explicit authorization rejection, and shared-service isolation.
- Direct Bridge verifier: 13 checks passed.
- Stable startup/Direct Bridge composition regression: 5 tests passed.

## Known limits and manual acceptance

Windows browser/WebView GUI interaction was not manually exercised in this automated session. No user GGUF model or private Workspace was used, so real-model native tool-call behavior and the visible end-to-end UI still require manual acceptance. The deterministic Agent tests cover native tool calls, missing tool calls, tool failure, no-match, invalid Citation rejection, and bounded recovery, but they are not presented as a real-model test.

## Rollback

No Git commit was created. Preserve the current worktree or source ZIP before manual acceptance. To roll back this release, restore the files listed by `git diff --name-only` from the 2.4.5 baseline while leaving `.git`, user databases, model files, settings, and Workspace documents untouched. Do not delete the retained OFES research source. Rebuild `public/bridge` after any source rollback so generated assets match the restored UI.
