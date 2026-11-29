# OFES v1.2 — Dynamic Presentation Prototype

Date: 2026-11-07
Base: Weavien 2.0 OFES v1.1 Bilateral Relation Negotiation.

## Objective

Test whether functional units can describe their own user interaction surface independently of implementation, and whether a host can derive a workspace view from currently active elements/relationships.

## Implemented

- Added `weavien/ofes/presentation.py` with `PresentationManifest`, `InputField`, and `OutputView`.
- Presentation manifests refer to an existing element ID and operation ID. Input/output fields are validated against the operation contract.
- Controls, output renderers, and layout types are allow-listed. Provider-supplied HTML, JavaScript, arbitrary component names, and executable expressions are not accepted.
- `DynamicUIRenderer.render_element()` generates a declarative view-model tree for a single element.
- `DynamicUIRenderer.render_relationship()` generates a workspace view from the currently active element IDs. Adding/removing a relationship changes the generated tree without changing the unit's own presentation manifest.
- This layer is independent of CodeMirror 6 and does not alter the main editor, Markdown source, file storage, or existing Weavien GUI.

## Changed files

- `weavien/ofes/presentation.py` (new)
- `tests/ofes/test_dynamic_presentation.py` (new)

## Validation

- Dynamic presentation tests: 4 passed.
- OFES suite: 42 passed.
- Daily Template / Knowledge / RAG targeted tests: 16 passed.
- JavaScript suite: 62 passed.
- Full Python suite: 334 passed, 1 skipped, 1 failed, 57 subtests passed.
- The sole failure is the known stale Direct Bridge generated HTML parity check. `public/bridge/main.html` lacks `daily-intention-summary`, `daily-plan-summary`, and `daily-open-plan` present in `index.html`. This milestone did not modify those assets.

## Scope and limitations

This is the declarative presentation contract and view-model generation prototype, not yet a live GUI mounted in the Weavien window. The next milestone should add a trusted frontend renderer for this allow-listed view model and connect it to relationship lifecycle events. UI actions must invoke existing element operations through the normal authorization boundary. Do not permit arbitrary provider HTML/JS.

## Design constraints

- Presentation is separate from functional contracts and implementations.
- UI is a projection of currently available elements and active relationships, not an authority over data or operations.
- Main editor remains CodeMirror 6; Markdown remains the content source of truth.
- Dynamic UI must not silently authorize file writes, deletes, or other side effects.
