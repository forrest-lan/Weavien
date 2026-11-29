# Weavien 2.2.1 — Existing AI Chain Integration Repair

## Root cause visible in 2.2.0 screenshot

The workbench was already passed the same `_RUNTIME.ai` object used by the
existing editor AI APIs, but the dedicated page did not expose the existing
model configuration or connection-test actions. The screenshot's
`llama.cpp · unconfigured` status means the AIService instance started with
no model path in the active application's data root; it is not evidence of a
separate OFES model runtime.

Source-mode `application_paths()` intentionally uses the extracted source
root as `USER_DATA`, so a clean source ZIP does not contain the user's private
`config/ai.json` or model credentials. Frozen/installed mode uses the stable
`%LOCALAPPDATA%/Weavien` data directory. No user config, key, or model file is
copied into the source ZIP.

## Repair

- The workbench now reads `ai_config_snapshot()` from the existing
  `NativeShellAPI` / `RuntimeBridge` / `HostRuntime.ai` chain.
- It can invoke the existing GGUF file picker and `ai_config_update()` to
  configure that same AIService instance.
- It can run the existing `ai_test_connection()` synthetic request before
  real analysis. No workspace content is sent by this test.
- The analysis and optional document writer continue receiving the same
  `_RUNTIME.ai` object used by the editor AI.
- AI availability remains tied to the provider's real health result; the UI
  never paints an unconfigured provider as ready.
- The OFES renderer is constrained to its parent column to prevent the
  horizontal overflow seen in the screenshot.

## User data safety

The source archive intentionally excludes user-specific AI settings and keys.
For a clean source extraction, choose the existing GGUF model through the
workbench control or run the workbench from the established Weavien data root.
For packaged Windows builds, the existing stable user data directory is reused.

## Validation

- Combined regression set after extraction: 53 passed, 1 deselected (the known fresh ProcessElement handshake test).
- Existing AI facade methods are exposed through the existing pywebview API.
- Python and JavaScript syntax checks are run during packaging.
- Final extracted ZIP regression is recorded in the release notes.
- Real Windows model selection and model inference still require local GUI
  acceptance; this environment cannot access the user's private model/config.
