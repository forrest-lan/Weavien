# OFES v1.7 — Python-First Architecture

## Architecture

OFES remains an additive capability layer. It does not replace Weavien's
`DocumentAPI`, `PluginRuntime`, `ContentRegistry`, file services, Markdown
source model, or CodeMirror 6 authority.

Python now owns:

- functional-element identity, capabilities, operation contracts, permissions,
  lifecycle and runtime state;
- contract-based capability matching and the authorized relationship lifecycle;
- active-relation topology, execution order, field mapping, validation, cycle
  detection, error propagation and trace generation;
- nested compositions that retain and invoke their original internal graph;
- the versioned `ofes.presentation/1.0` runtime presentation contract.

The JavaScript renderer accepts that contract, renders safe controls, disables
execution until required inputs are present, dispatches actions to Python, and
re-renders the returned state. It contains no topology or pipeline execution
logic.

## Local host API

- `ofes_presentation()` returns the complete current presentation.
- `ofes_action(action, payload)` sends a user action to Python and returns the
  refreshed presentation.

Both endpoints reuse `RuntimeBridge` and `NativeShellAPI`; no socket server or
new dependency was introduced.

## Deterministic acceptance experiment

`build_deterministic_workbench()` registers three autonomous local elements:

1. Knowledge: `topic -> sources`
2. AI Analysis: `sources -> insight`
3. Knowledge Summary: `insight -> summary`

The coordinator discovers compatible operations by public contract, proposes
relations, records explicit local-user authorization, and activates them. The
provider is deterministic and is not represented as real AI inference.

Supported actions include execution, relation suspension/resumption/dissolution,
wrapping the pipeline as `composition.research`, attaching it to a fourth
Publisher element, and dissolving that external relation without touching the
internal graph.

## Rollback

Restore the v1.6 source ZIP, or replace the files listed in the delivery report
with their v1.6 versions and remove `nested.py`, `workbench.py`, and the v1.7
tests. No data migration or user-document rollback is required.
