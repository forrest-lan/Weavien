# OFES v0.8 — Capability Registry and Independent Coordinators

Date: 2026-11-07  
Base: Weavien 2.0 OFES v0.7 Cross-Process Elements.

## Objective

Move from manually named provider replacement toward capability discovery, and test that multiple independent coordinators can organize the same published functional capabilities without sharing relationship state.

## Implemented

### Capability Registry
- Added metadata-only `CapabilityRegistry` and immutable `CapabilityRecord`.
- Providers register a provider ID, manifest, metadata and online state.
- Consumers discover providers by operation ID and compatible input/output field types, not by implementation name.
- Providers can heartbeat, go offline, rejoin, and be removed.
- Offline providers are excluded by default but can be explicitly included in discovery.
- The registry does not start, stop, or invoke providers; lifecycle remains with the runtime/host.

### Runtime integration
- `WeavienOFESRuntime` now owns a capability registry for published local endpoints.
- Successful element replacement updates the capability record while preserving provider identity.
- Detaching an element marks its capability record offline.

### Independent coordinators
- Added tests creating two separate `OFESCoordinator` instances.
- Both register the same element manifests and independently create/activate relationships.
- Dissolving or suspending a relation in one coordinator does not mutate the other coordinator's relationship state.
- Both can discover the same published capabilities independently.

### Process lifecycle fix
- Fixed a shutdown deadlock in `ProcessElement`: closing the buffered stdout stream while its pump thread blocks in `readline()` could wait forever on the stream's read lock.
- The child is terminated first; stdin is closed, and the daemon stdout pump exits when the child closes its pipe.

## Changed files
- `weavien/ofes/registry.py`
- `weavien/ofes/weavien_adapters.py`
- `weavien/ofes/process.py`
- `tests/ofes/test_capability_registry.py`
- `tests/ofes/test_independent_coordinators.py`
- `tests/ofes/test_weavien_adapters.py`

## Validation
- OFES tests: 28 passed.
- Daily Templates / Knowledge / RAG targeted tests: 16 passed.
- JavaScript tests: 62 passed.
- Full Python suite: 320 passed, 1 skipped, 1 failed, 57 subtests passed.
- Python compileall: passed.

The sole full-suite failure remains the known stale Direct Bridge generated HTML parity test. `public/bridge/main.html` is missing `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan`; official generated assets require esbuild and were not manually edited.

## Boundaries / not yet claimed
- Capability registry is currently in-memory and local to a runtime; no persistence, cross-host discovery, authentication, trust or lease expiry.
- Multiple coordinators are tested as independent control planes over the same manifest descriptions; they do not yet share a live network registry or distributed consensus.
- The process transport is local stdio JSON-lines; it is not a security sandbox.
- Windows GUI, packaged EXE and Direct Bridge rebuilt assets have not been validated in this milestone.

## Architectural conclusion

The coordinator is now demonstrably not a global singleton: multiple coordinators can hold independent relationship graphs over the same published capabilities. Capability discovery is separated from lifecycle and invocation. The next step should test capability selection and failover between two providers implementing the same operation contract, while preserving explicit user authorization and avoiding automatic failover for side-effecting operations.
