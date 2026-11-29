# OFES v0.7 — Cross-Process Functional Element

Date: 2026-11-07
Base: Weavien 2.0 OFES v0.6 Replaceable Elements.

## Objective

Move a functional element out of the host Python process while preserving its public manifest, operation contract, and use inside an existing composition.

## Implementation

- Added `weavien/ofes/process.py` with `ProcessElement`.
- The host launches a child process and performs a startup handshake (`element_id`, `version`).
- Invocation uses newline-delimited JSON request/response messages over stdin/stdout.
- A dedicated stdout pump feeds a thread-safe queue, allowing bounded startup and invocation waits without competing reads on `TextIOWrapper`.
- Parent validates input and output payloads against the existing `OperationContract`.
- Child process is independently terminable; invocation timeout and transport failure are surfaced to the caller.
- No network listener, database, container runtime, or new third-party dependency was introduced.
- Added a deterministic external Knowledge provider fixture.
- Replaced the in-process Knowledge element with the subprocess provider while retaining the same composition object, Daily Templates element, and AI element.

## Changed files

- `weavien/ofes/process.py`
- `tests/ofes/fixtures/process_knowledge_provider.py`
- `tests/ofes/test_process_element.py`
- `tests/ofes/test_weavien_adapters.py`

## Validation

- OFES tests: 23 passed.
- Daily Templates / Knowledge / RAG targeted tests: 16 passed.
- JavaScript tests: 62 passed.
- Full Python suite: 315 passed, 1 skipped, 1 failed, 57 subtests passed.
- Python compilation: passed.

The only full-suite failure is the known stale generated Direct Bridge HTML parity check. `public/bridge/main.html` lacks `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan`; the official bridge generator requires esbuild, unavailable in this environment. Generated assets were not hand-edited.

## Experiment conclusion

The Knowledge provider ran in a separate OS process. The unchanged Knowledge-to-Daily-Plan composition invoked it through the same manifest and operation contract, received a `memory://process/...` source, and passed that source to AI. Daily Templates and AI remained in the host process and did not need modification.

This demonstrates local cross-process substitutability. It does not yet demonstrate remote network transport, hostile-code sandboxing, authentication, multi-host discovery, durable queues, or crash recovery/retry semantics. Standard input/output is a local transport prototype, not a security boundary.

## Next

1. Add process lifecycle ownership and graceful shutdown to the runtime host.
2. Add provider health/status reporting and explicit restart policy.
3. Define a transport-neutral invocation envelope before adding a network transport.
4. Keep remote execution opt-in and permission-scoped; never treat a subprocess as a sandbox.
