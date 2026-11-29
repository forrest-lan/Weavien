# Weavien stable/workbench — Read-only Agent recovery patch

## Base and scope

Base: user's uploaded `Weavien-2.4.5.zip` from the uncommitted `stable/workbench` working tree.

The existing OFES isolation, Daily Workbench, ordinary AI, Workspace and Knowledge implementations are retained. This iteration changes only the read-only Agent fallback, matching tests for the stable shell, and the Git ignore policy for `.dsh/`.

## Root cause

`services/ai/agent_runner.py` previously raised `agent_tool_not_used` when the first tool-enabled completion returned ordinary prose instead of `tool_calls`. Some local GGUF chat templates can decline tool calls with `tool_choice=auto` while still returning text. This is not evidence that a search occurred.

## Behavior change

When a first-turn response has no calls:

1. Reuse the existing PluginRuntime `invoke_tool()` with `notes.search` / `knowledge.search` that are already registered, permitted, and read-only for the requested retrieval mode.
2. Pass the original question and a bounded limit through the existing source permission and tool dispatch boundaries; do not access files, SQLite or providers directly from AgentRunner.
3. On real tool failure, surface `agent_tool_failed:<reason>` rather than claiming retrieval success.
4. When there is no evidence, return an honest `no_match` message with an empty citation list; do not ask the model to invent an answer.
5. With retrieved citations, send untrusted excerpts back for a second model turn, referencing only the returned citation IDs. Reject invented `[N#]` / `[K#]` markers. Do not fabricate any `tool_calls` or synthetic tool-role messages.
6. Existing native tool-calling behavior, AI document editing, ordinary rewrite, selection, copy, preview replace and CM6 ownership are unchanged.

Boundaries: This fallback is not a full guarantee for every local model. If a second model turn requests further tool calls, it returns an explicit error rather than pretending to have executed them. Actual interactive GGUF validation remains necessary.

## Verification in this environment

- AI/Agent focused tests: 22 passed (including 4 new fallback/failure/citation tests).
- Python full tests: 514 passed, 1 skipped, 3 failed, 57 subtests passed.
- The three full-test failures relate exclusively to stale generated `public/bridge/main.html`, which still contains OFES UI. The active `index.html` is stable-only.
- Node full suite: 85 passed, 0 failed.
- `python app.py` GUI and local GGUF: not verifiable in this Linux sandbox; requires Windows/Anaconda user validation.

## Direct Bridge caution

`public/bridge/main.html` and `main.js.gz` are **not synchronized** with the current source shell in the uploaded baseline. The optional Direct Bridge/frozen EXE route must not be released from this artifact until rebuilt using `node tools/build_bridge_assets.cjs` in an environment with esbuild, then verified. The normal HTTP-source `python app.py` path does not depend on those generated assets.

## Manual acceptance (Windows)

1. Back up the current `D:\Weavien-2.4.5` worktree or extract this ZIP to a separate directory. Keep `.git/` and local data unchanged.
2. Launch VS Code via Anaconda Navigator as usual, select that project's folder, run `python app.py`.
3. Check Daily Workbench, editing, normal AI rewrite, preview replace and insert.
4. Use Deep Search (read-only) with an indexed knowledge query. Verify real citation paths, source excerpts and no `agent_tool_not_used`.
5. Try an out-of-scope query. It should explicitly report no matching evidence, with no fabricated citation.
6. Confirm OFES does not appear in normal startup.
7. Only after successful GUI acceptance, commit to `stable/workbench`. Do not merge into `main` or `research/evolution`.
