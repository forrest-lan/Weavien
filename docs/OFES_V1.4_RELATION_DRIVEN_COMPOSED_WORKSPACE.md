# OFES v1.4 — Relation-Driven Composed Workspace

Date: 2026-11-08
Base: Weavien 2.0 OFES v1.3 Dynamic UI Renderer.

## Goal

Validate that a multi-unit workspace can be derived from active OFES relationships rather than a pre-authored page layout.

## Implementation

- Added `DynamicUIRenderer.render_composition()` to build a composition view model from active `RelationRecord` objects.
- Only endpoints participating in active relations and having both a manifest and presentation declaration are included.
- The view model includes relation edges, source/target operations, field mappings and purpose.
- Added browser-side `mountComposition()` to render the composition title, each available element UI and a readable relationship list.
- The renderer still uses the existing safe element renderer; values are written as text, not interpreted as HTML.
- Relationship dissolution changes the generated view model on the next render. The host owns refresh/re-render lifecycle.

## Validation

- New composition-presentation tests: 2 passed.
- OFES suite: 44 passed.
- Daily Templates / Knowledge / RAG tests: 16 passed.
- JavaScript suite: 62 passed.
- Python compileall: passed.
- Full Python suite: 336 passed, 1 skipped, 1 failed, 57 subtests passed.

## Known unrelated failure

`tests/test_direct_bridge.py::test_generated_bridge_contains_current_workbench_and_knowledge_shell` still fails because the generated Direct Bridge HTML lacks:
- `daily-intention-summary`
- `daily-plan-summary`
- `daily-open-plan`

The project-generated Bridge assets were not changed in this milestone.

## Boundaries

- This is a compositional view-model and browser DOM renderer, not yet integrated into the main Weavien application window.
- It does not yet perform automatic dataflow execution between related operations; relation field mappings are displayed as topology metadata.
- The host must explicitly re-render after relation lifecycle events.
- No Windows GUI or packaged EXE regression has been performed.

## Next experiment

Add a host-owned composition session that listens to relation changes, re-renders the workspace, and routes user submissions through the existing authorized element invocation path. Then verify that adding/removing a relation changes the live UI without reloading the application.
