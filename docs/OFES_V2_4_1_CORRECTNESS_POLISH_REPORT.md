# Weavien 2.4.1 — OFES Correctness Polish Report

Date: 2026-11-12

## Scope

This patch addresses the two reproduced P1 defects from the 2.4.1 source audit and closes the callback-owner persistence gap. It intentionally keeps the product version at 2.4.1 because the work is a correctness-polish source build, not a new feature release. No front-end source changed.

## 1. Release callback timeout and retry race

### Previous failure mode

A callback ran in a daemon thread when a timeout was configured. `join(timeout)` returned while the thread could still be executing. The lease was marked failed, and a later manual or scheduled retry could invoke the same callback concurrently with the still-running attempt.

### Correction

- Track the live callback worker by lease ID.
- Do not start another callback while the previous worker is alive.
- Treat a timeout as an **unknown external outcome**, not as cancellation or proof of failure.
- Keep timed-out leases out of automatic retry scheduling.
- Add `reconcile_timed_out_release(...)`. The owner must wait for the worker to stop, inspect the external resource, and explicitly confirm whether release committed. Only an explicit `externally_released=False` confirmation permits retry; `True` finalizes the lease without repeating the side effect.
- Persist callback state `running` before invoking the callback. If the process restarts while a callback was running, recovery marks the outcome unknown and requires the same owner reconciliation.
- Include callback ID and generation in timeout audit records.

This does not claim Python threads can be cancelled. A callback that ignores timeout can continue running; the manager now prevents overlapping retries and requires reconciliation. External callbacks should still implement idempotency using the stable release key/fencing descriptor.

## 2. Callback owner persistence and rebinding

- `ResourceLease` now carries `callback_owner`.
- Lease Journal persists it instead of writing an empty string.
- Upserts retain the owner identity.
- After restart, a handler ID rebound by a different owner is treated as unbound and is not invoked.
- Added regression coverage for owner persistence and mismatched-owner rejection.

No schema change was required because the 2.4.1 journal already contains the `callback_owner` column.

## 3. Chinese compound-topic retrieval precision

### Previous failure mode

Overlapping bigrams such as `知识` and `识库` could be counted as two independent concepts. A document containing only `知识库` could therefore pass the coverage threshold for `知识库检索`, despite having no retrieval evidence.

### Correction

- Replace overlapping-bigram concept counting with a small, transparent longest-match CJK concept lexicon.
- Unknown CJK runs remain one opaque concept instead of being split into overlapping fragments. This deliberately favors precision over speculative recall.
- Chinese compound queries require every segmented concept to be evidenced.
- Evidence may occur in separate chunks of the same indexed source/document. The service aggregates coverage at document scope and returns the contributing chunks, preserving their individual citation identities.
- A separate document containing only one of the concepts is not returned.
- Existing broad ASCII lexical fallback is retained to avoid regressing English/identifier-oriented workbench queries.

This is a deterministic lightweight tokenizer, not a general-purpose Chinese NLP model. The lexicon is intentionally inspectable and should be expanded with regression examples as user vocabulary grows.

## 4. Changed files

- `weavien/ofes/resource_leases.py`
- `weavien/ofes/lease_store.py`
- `services/knowledge/local_knowledge.py`
- `tests/ofes/test_lease_lifecycle_v240.py`
- `tests/test_retrieval_compounds_v241.py`
- `README.md`
- `README.zh-CN.md`
- `docs/VERSION.md`
- `docs/CHANGELOG.md`
- `docs/OFES_V2_4_1_CORRECTNESS_POLISH_REPORT.md`
- `docs/RELEASE_MANIFEST.json` (regenerated after packaging inputs were finalized)

## 5. Validation executed in this environment

| Command | Result |
|---|---|
| `PYTHONPATH=. pytest tests -q -p no:cacheprovider` | 480 passed, 1 skipped, 57 subtests passed |
| `node --test tests/*.test.cjs tests/*.test.mjs` | 81 passed, 0 failed |
| `python -m compileall -q app.py weavien services hosts runtime tests` | passed |
| `python tools/verify_bridge_assets.py` | 13/13 checks passed |
| `python tools/verify_v240_e2e.py --mode rag` | passed; real SQLite/FTS, 2 valid citations, compound query ready, honest no-match |
| `python tools/verify_v240_e2e.py --mode full-test-double` | passed; real RAG and FileSystemService save; provider explicitly marked as deterministic test double |
| `python tools/verify_v240_e2e.py --mode full` | not passed: no configured/available AI provider in this environment (exit 2) |
| `python tools/verify_single_window_gui.py --transport http` | not run: environment is not Windows (exit 3) |

The full Python suite was rerun after the final retrieval adjustment. Node tests, compile check, bridge verification, and both RAG/test-double E2E checks were also rerun.

## 6. Not verified

- Windows pywebview GUI and actual one-window behavior.
- Windows packaged EXE / WebView2 clean-machine behavior.
- User's private Workspace, personal knowledge index and actual local files.
- Real GGUF / llama.cpp generation in this environment.
- Cross-process or cross-host distributed locking. The implementation provides local journal recovery and in-process callback exclusion, not a distributed consensus protocol.

## 7. Release status

This is a correctness-polish source candidate based on Weavien 2.4.1, not a published Windows release. Do not describe the deterministic test-double run as a real-model E2E. Windows and user-data acceptance remain mandatory before publication.
