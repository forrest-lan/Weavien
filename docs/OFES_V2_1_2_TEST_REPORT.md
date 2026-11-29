# OFES v2.1.2 Candidate Test Report

## Current Linux verification

| Suite | Result |
|---|---:|
| OFES complete suite | 121 passed |
| Python complete suite | 418 passed, 1 skipped, 57 subtests passed |

The full Python suite was run from the extracted candidate source. No Windows GUI,
Windows onedir build, real AI model, forced parent-kill process-tree test, or cross-host
filesystem test was performed.

## New coverage

- Partial identity metadata cannot downgrade to legacy format.
- HMAC snapshot authentication and missing-key rejection.
- Snapshot tampering with recomputed SHA-256 is still rejected by HMAC.
- Checkpoint sequence persists across RecoveryManager and runtime recreation.
- Conflicting same-sequence checkpoint digest is rejected.
- Uncommitted sequence reservation does not invalidate the last committed checkpoint.
- Concurrent sequence reservations are unique and monotonic.
- Process launch/restart rotates the freshness nonce.
- A stale process-ready nonce is rejected.

## Interpretation

These tests prove the implemented behavior under the tested Linux/Python environment.
They do not establish strong process identity, compromised-host resistance, distributed
consensus, exactly-once side effects, or platform-independent orphan-process cleanup.
