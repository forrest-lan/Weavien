# Weavien AI Local Runtime — Phase 2C

## Delivered in this increment

- Added request IDs to the Agent -> AIService -> Provider tool-completion call chain.
- The RuntimeBridge now forwards its outer stream request ID into AgentRunner, so the existing `ai_cancel(request_id)` can target the corresponding non-streaming tool-selection HTTP request.
- `LocalServerProvider.complete_with_tools()` registers that request ID against its HTTP connection. `cancel()` closes only the matching connection; cleanup removes the ID when the request exits.
- The in-process `LocalLlamaProvider` accepts the compatible request ID argument but retains its documented limitation: native non-streaming llama-cpp calls cannot be safely interrupted in-process.
- SSE reads use `HTTPResponse.read1()` when available so small streamed frames can be delivered without waiting for a full 4096-byte read.
- Added explicit `unload()` and `reload()` lifecycle methods. Unload refuses while requests are active; shutdown prevents new starts and closes owned resources.
- Added tests for request-ID propagation, targeted cancellation, duplicate IDs, unload-while-busy, and existing Agent behavior.

## Verification

Command:
`python -B -m pytest -p no:cacheprovider tests -q`

Result:
`237 passed, 1 skipped, 57 subtests passed`.

## Important limits

- HTTP connection cancellation remains best-effort. This does not prove the llama-server process has stopped native generation or released its slot.
- The pinned Windows llama-server build is not yet selected or included. No real GGUF/server integration, Windows Job Object execution, GPU/CPU fallback, or clean-machine portable build was performed.
- Existing in-process llama-cpp tool completion remains non-interruptible while blocked in native inference.
- The new LocalServerProvider remains opt-in/unregistered in the default AIService configuration; existing user-facing model settings and default provider are unchanged.

## Next gate

Select and verify one exact Windows x64 llama.cpp server build and its full DLL/license manifest. Then run real server tests for tool calling, SSE, client-disconnect cancellation, slot recovery, concurrent requests, model unload/reload, and owned-process cleanup on Windows.
