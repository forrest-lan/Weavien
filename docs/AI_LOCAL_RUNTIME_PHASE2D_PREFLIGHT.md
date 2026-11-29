# Weavien AI Phase 2D — Windows runtime preflight

## Baseline and scope

Based on `Weavien-AI-Local-Runtime-Phase2C-source.zip`.

This increment introduces a **runtime manifest validation gate**. It does **not** bundle, download, launch, or enable a real `llama-server.exe` and does not change AIService, CM6, DocumentAPI, Record Tools, or existing in-process inference.

## Changes

- `tools/llama_runtime_manifest.py`: strict versioned JSON manifest and SHA-256 checks for runtime executable and DLLs, reject missing/empty/duplicate/undeclared files and unsafe paths.
- `tools/verify_windows_bundle.py`: when a server executable or runtime directory appears, require a valid manifest; reject servers outside the declared runtime directory. Preserve existing privacy and release checks.
- `tests/test_llama_runtime_manifest.py`: seven offline negative/positive tests.

## Expected manifest layout (future runtime only)

Place files under `_internal/runtime/` in a Windows onedir bundle. Manifest path: `_internal/runtime/llama-server-runtime.json`.

Example *schema* (not actual binary hashes):

```json
{
  "schema_version": 1,
  "runtime_version": "PINNED_UPSTREAM_BUILD_ID",
  "source_url": "https://UPSTREAM_RELEASE_URL",
  "license": "SPDX_OR_VERIFIED_LICENSE",
  "architecture": "windows-x64",
  "files": [
    {"path": "runtime/llama-server.exe", "sha256": "64_LOWERCASE_HEX_CHARACTERS"},
    {"path": "runtime/ggml.dll", "sha256": "64_LOWERCASE_HEX_CHARACTERS"}
  ]
}
```

The example is illustrative; do not use placeholder values for a real release. Every actual executable, DLL and resource file must be enumerated and hashed from the exact chosen build. License redistribution permissions and third-party notices require separate legal/compliance review.

## Verification performed

`python -m pytest -p no:cacheprovider tests -q`

Result: `244 passed, 1 skipped, 57 subtests passed`.

## Not yet verified

- No pinned Windows x64 llama.cpp distribution was provided in this workspace.
- No real GGUF load, health check, SSE, Agent tool call, HTTP disconnect cancellation or slot recovery was performed.
- No Windows Job Object test, portable PyInstaller build, or clean-machine GUI test was performed.
- Manifest verification is a necessary gate, not proof of runtime ABI compatibility or runtime behavior.

## Next practical gate

Obtain the exact upstream Windows x64 llama-server release archive with license and DLLs, pin its version and hashes, then run on Windows using a small known-good GGUF. Test startup, repeated chat, SSE, Agent tool calls, cancellation and slot recovery, shutdown and orphan process prevention. Do not change the default Provider before these tests pass.
