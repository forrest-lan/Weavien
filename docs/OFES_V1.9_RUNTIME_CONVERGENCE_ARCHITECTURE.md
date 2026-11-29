# OFES v1.9 Runtime Convergence Architecture

## Decision

The main application owns one authoritative OFES coordinator and one shared endpoint/registry set. Capability workbenches may expose scoped views over that shared authority.

## Why a scoped coordinator view is necessary

The application already exposes legacy `weavien.*` adapter elements for document, AI, storage, daily templates and knowledge. The v1.8 real-capability workbench exposes `unit.*` elements for retrieval, analysis, summary and dynamically registered document writing.

Sharing a coordinator without scoping graph reads would allow unrelated active relations from another application composition to enter the workbench's topological order. `_ScopedCoordinator` therefore delegates mutations and authoritative relation storage to the host coordinator, but filters manifests, relation reads and contract suggestions to the workbench's registered member IDs.

## Registration lifecycle

1. `app.py` creates `WeavienOFESRuntime` and registers existing adapters.
2. `build_real_workbench(..., runtime=api.ofes_runtime)` registers real capability units in the same coordinator, endpoint directory, ElementRegistry and CapabilityRegistry.
3. Dynamic elements registered by the workbench are added to those same shared registries.
4. The workbench graph view remains scoped to its own units.

## Explicit non-goals

- Do not replace PluginRuntime with OFES.
- Do not move editor state or document ownership out of CM6/DocumentAPI.
- Do not add a second filesystem API.
- Do not make GUI JavaScript authoritative for capability or relationship decisions.
- Do not add a fixed workflow page in this phase.
