# Weavien 2.0 — No Privileged Element implementation note

## Scope

This increment establishes the platform-as-peer boundary without changing the
existing editor, PluginRuntime, DocumentAPI, CM6, file services, or main UI.

## Changes

- Added `PlatformElement`, a normal `FunctionalElement` adapter exposing only
  `workspace.present` and `workspace.dispatch`.
- Platform callbacks are injected by the host. The adapter has no registry,
  relation, topology, business execution, or lifecycle ownership privileges.
- Added `docs/ofes/OFES_CORE_EVOLUTION_PROTOCOL.md`, defining autonomy,
  coupling, closure, execution, decoupling, recovery, and the no-privileged-
  element principle.
- Added tests proving the platform adapter is an ordinary element and can be
  registered by the same coordinator without gaining special authority.

## Validation

- OFES tests: 61 passed.
- Node tests: 69 passed.
- Full Python suite: 355 passed, 1 skipped, 1 known failure.
- Known failure: `tests/test_direct_bridge.py::test_generated_bridge_contains_current_workbench_and_knowledge_shell`.
  `public/bridge/main.html` is stale and lacks the current Daily Workbench and
  OFES workspace IDs already present in `index.html`. This requires the normal
  Direct Bridge asset build; no generated bundle was manually patched.

## Not claimed

This increment does not yet implement the complete runtime coupling transaction,
resource lease manager, multi-composition concurrency isolation, or automatic
recovery engine. Those are specified in the protocol and remain subsequent
implementation work. No WebView2 manual GUI test or Windows executable build
was performed.
