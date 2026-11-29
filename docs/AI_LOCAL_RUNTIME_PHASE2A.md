# AI Local Runtime — Phase 2A Process Ownership Foundation

## Scope

This increment adds a standard-library process ownership primitive only. It does not yet add `llama-server` HTTP transport, model health polling, runtime manifest, model loading, or AIService integration.

## Added

- `services/ai/providers/local_runtime.py`
  - `OwnedProcess` starts one explicitly configured executable using an argument list (never a shell).
  - Records the exact `Popen` handle/PID and reports lifecycle snapshots.
  - Supports optional append-only local log capture.
  - On Windows, creates a Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and assigns the directly-created process to it; closing the owned job terminates its process tree.
  - On non-Windows platforms, starts a new session and terminates only the directly-owned process. This is a development/test fallback, not a production process-tree guarantee.
  - It never searches by process name, attaches to a port, or kills an unrelated server.

## Tests

Added `tests/test_local_runtime_process.py`:
- Missing executable is rejected before spawn.
- Owned process starts and is stopped.
- Stop is idempotent.

Full suite result in this execution environment:
`229 passed, 1 skipped, 57 subtests passed`.

## Important unverified items

- Windows Job Object behavior has not been executed on Windows in this environment.
- No pinned `llama-server.exe` or DLL runtime was supplied, so no real server launch or health check was possible.
- No HTTP Provider or request-level cancellation is implemented in this increment.
- `OwnedProcess` is not wired into `AIService` or `ProviderRegistry`; current `llama.cpp` provider remains unchanged.
- The process supervisor is a foundation, not a user-ready local runtime.

## Next implementation gate

Before integrating a real server, select and pin a Windows x64 llama.cpp build, record its license/source/version and SHA-256 manifest, then validate Job Object assignment, health endpoint, streaming, request cancellation, tool calls, and clean shutdown on Windows.
