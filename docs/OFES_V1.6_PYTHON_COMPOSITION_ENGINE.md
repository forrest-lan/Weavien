# OFES v1.6 — Python Composition Engine

Date: 2026-11-08
Base: Weavien 2.0 OFES v1.5.2 GUI Lab.

## Decision

Python is the authority for functional contracts, relation topology, composition ordering and dataflow execution. JavaScript remains a replaceable presentation adapter only; this milestone deliberately does not move composition decisions into the GUI.

## Implementation

Added `weavien/ofes/composition_engine.py`:

- `CompositionEngine.topology()` derives a deterministic topological order from active relations.
- Cyclic active relation graphs are rejected before execution.
- `CompositionEngine.execute()` invokes independent local endpoints in topological order.
- Relation `field_map` entries transfer source outputs into target inputs (`target_input <- source_output`).
- Endpoint contracts remain authoritative for input/output validation and permissions.
- Execution returns per-element inputs/outputs and the actual execution order.
- Dissolved/suspended relations are excluded because only active relations participate.

Exported `CompositionEngine`, `CompositionExecution`, and `ElementExecution` from `weavien.ofes`.

Added `tests/ofes/test_composition_engine.py` covering a three-unit dataflow, relation dissolution, cycle rejection, and invocation context forwarding.

## Validation

- New engine tests: 4 passed.
- OFES suite: 48 passed.
- Daily Templates / Knowledge / RAG suite: 16 passed.
- JavaScript suite: 62 passed.
- Python compileall: passed.
- Full Python suite: 340 passed, 1 skipped, 1 failed, 57 subtests passed.

Known pre-existing failure:
`tests/test_direct_bridge.py::test_generated_bridge_contains_current_workbench_and_knowledge_shell`
The generated Direct Bridge HTML omits `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan`. This is outside the OFES Python engine changes and was already failing in v1.5.

## Explicit boundaries / not yet done

- The standalone v1.5 GUI still runs its demonstration dataflow in JavaScript. This v1.6 milestone establishes and tests the Python execution authority; it does not yet connect the browser demo to a Python HTTP/RPC host.
- No live local AI/RAG provider is connected by these tests; test endpoints are deterministic local functions.
- No nested-composition-as-element API yet. That is the next Python-core experiment after the dataflow boundary is accepted.
- No changes to CodeMirror 6, the main Weavien GUI, Daily Workbench, or Markdown persistence.
- No Windows packaged application regression performed.

## Next step

Add a thin local host adapter that accepts a task invocation and routes it to `CompositionEngine`; let the JS renderer submit user input and display the returned Python-generated execution result. Keep all topology decisions and dataflow inside Python.
