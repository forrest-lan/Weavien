# Weavien 2.3.3 — OFES Architecture Audit

Audit baseline: `Weavien-2.3.2-OFES-Native-Observer-Host-Fix.zip`

Baseline SHA-256: `EC41DDFCA7D2E3046849D6BFB66FAD13E1EC1B19C68E3330ABFC538527C4A703`

The unpacked source was compared entry-by-entry with the baseline archive before
implementation. There were no changed or missing source files. The only extra
files were runtime user data (`config/ai.json`, `settings.json`,
`workspace-recovery.json`, and the two SQLite indexes); they are not source and
must not be included in the release archive.

## Findings

1. `app.py` creates an `OFESObserverWindow` in addition to the main pywebview
   window. `RuntimeBridge`, `NativeShellAPI`, and `js/main.js` expose and invoke
   the corresponding child-window API. Browser mode falls back to
   `window.open()`. This is the direct cause of the split-window product model.
2. `js/ofes/ofes_workspace.js` and the Python-owned dynamic renderer already
   provide an unused main-window View Host implementation. Reusing them avoids
   a second UI or business workflow.
3. The application owns one `HostRuntime`, one `AIService`, one `RagBridge`, one
   `FileSystemService`, and one shared OFES runtime. The real workbench correctly
   receives these instances, but some state is captured too early (notably the
   workspace root used by report saving).
4. The product RAG plugin owns the existing `RagService`, its reference index,
   its workspace-note index, chunking, FTS search, reranking, and citation IDs.
   OFES already calls this service through the shared `RagBridge`; no replacement
   RAG is needed.
5. `RagBridge.retrieve()` collapses an unavailable provider into an empty list.
   The OFES knowledge unit then reports an empty result and the analysis unit
   converts every empty case to `knowledge_sources_empty`. It cannot distinguish
   missing stores, pending initialization, an empty index, unavailable workspace,
   no match, provider failure, or retrieval exceptions.
6. Workspace selection emits `file:workspaceChanged`, but the RAG plugin's
   existing `notes.reindex` command is not invoked by that transition. Its
   background queue can also still be indexing when an OFES composition starts.
7. The analysis unit uses the existing `AIService` instance and passes citation
   snippets, but its status only exposes general health. Successful inference,
   structured validation, raw response retention, uncertainty, and conflicting
   evidence are not represented separately.
8. The original AI assistant already routes multi-capability intent into the
   OFES composition and obtains explicit relationship authorization. Execution
   is synchronous, so the assistant receives only final progress even though the
   Python composition engine owns the real step state.
9. Report preview is correctly non-persistent and saving uses the existing
   `FileSystemService`. However, the workspace root is captured at startup and
   overwrite requires only the general save confirmation, not a distinct
   overwrite confirmation.
10. HTTP, pywebview, and Direct Bridge share `index.html`/`js/main.js`, but the
    generated Direct Bridge bundle must be rebuilt after the View Host change.

## Implementation plan

1. Remove only the OFES child-window host and transport endpoint. Mount the
   existing OFES renderer in a full-area main-window View Host that preserves the
   editor DOM/CM6 instance, document tabs, sidebars, and AI state.
2. Extend the shared RAG bridge with diagnostics and workspace-refresh binding
   to the plugin's existing `notes.reindex`; wait for its existing background
   queue at retrieval boundaries and return precise error codes.
3. Strengthen the existing AI analysis adapter with bounded JSON recovery,
   schema validation, raw response retention, and explicit fact/inference/
   uncertainty/conflict/verification fields.
4. Expose Python-owned composition progress and use an asynchronous bridge task
   from the original AI assistant; do not implement workflow decisions in JS.
5. Resolve the active workspace at save time, add a read-only save preview, and
   require separate overwrite confirmation before calling `FileSystemService`.
6. Add focused Python and Node integration tests, run the existing full suites,
   record real versus mock validation honestly, rebuild Direct Bridge assets,
   and create the flat source ZIP plus SHA-256 file.

## Implementation result

The plan above is implemented. OFES now mounts in the main document as an
overlay View Host, uses the already-created `RagBridge`, `AIService`,
`FileSystemService`, coordinator and composition engine, and reports Python
execution progress through the original AI assistant. The obsolete
`hosts/ofes_observer_window.py` and all OFES child-window APIs were removed.

The baseline archive remains unchanged. Its recorded SHA-256 is the value at
the top of this report. User configuration and the two local SQLite indexes
were neither modified nor included in the release archive.
