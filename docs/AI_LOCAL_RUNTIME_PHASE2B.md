# Weavien AI Local Runtime — Phase 2B

## Delivered

- Added `LocalServerProvider`, an OpenAI-compatible HTTP adapter for a locally owned `llama-server`.
- Supports `/health`, `/v1/models`, `/v1/chat/completions`, non-streaming chat, streaming SSE, and tool-call response extraction.
- Uses loopback `127.0.0.1` only.
- Starts the executable lazily through the Phase 2A `OwnedProcess` supervisor.
- Uses explicit argument arrays and no shell.
- Exposes the provider from `services.ai.providers`.

## Deliberately not enabled by default

The new provider is not registered in `AIService`'s default registry and is not wired to the model settings UI. This avoids exposing an incomplete runtime choice before a pinned Windows runtime, manifest, and GUI configuration exist. Existing `llama.cpp` behavior is unchanged.

## Cancellation limitation

Streaming cancellation closes the matching HTTP connection. This is transport-level best effort only. The actual pinned llama.cpp server build must be tested to prove that disconnect aborts native generation and releases its slot. Tool completion is currently non-streaming and the existing AIService/Agent request contract does not yet propagate a stable request ID into that call; request-scoped tool-call cancellation is therefore not claimed.

## Verification

Fake OpenAI-compatible HTTP server tests cover:
- chat response mapping;
- SSE stream parsing;
- tool-call response extraction;
- model listing;
- duplicate stream request IDs.

These are protocol tests, not a substitute for real llama-server integration tests.
