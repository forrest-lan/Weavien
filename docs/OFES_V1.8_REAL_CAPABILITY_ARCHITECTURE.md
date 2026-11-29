# OFES v1.8 — Real Capability & Autonomous Evolution

## Boundary

Python remains authoritative for capability declarations, availability,
relationship proposals, authorization, topology, execution, transfer records,
provider errors and presentation state. JavaScript renders the returned
contract and forwards user actions.

No RAG, AI Provider, file service, plugin runtime, editor or document-source
implementation was duplicated.

## Reused capabilities

- Knowledge calls `RagBridge.retrieve("mixed", ...)`, which uses the existing
  reference-knowledge and Workspace-note indexes.
- AI Analysis calls the configured `AIService.chat()` and reports Provider
  health from `AIService.status()`.
- Confirmed writes use the existing OFES `storage_element`, which delegates to
  `FileSystemService.save_markdown()` and preserves Workspace path bounds.

## Autonomous capability protocol

`ElementManifest` now declares external `ResourceRequirement` records in
addition to operations, inputs, outputs, permissions and capabilities.
`FunctionalElement` exposes runtime availability, Provider metadata, lifecycle,
resource state, invocation count and the last error.

`OFESCoordinator.relationship_suggestions()` matches complete operation
contracts but does not create or authorize a relation. A suggestion becomes a
`proposed` relation only through an explicit action, and requires separate user
authorization before activation.

`AutonomousWorkbenchService` derives roots, required inputs, executable state,
unit order and upstream/downstream links from active contracts and relations.
It contains no Knowledge/Analysis/Summary identity checks.

## Real units

- Knowledge: `topic:string -> research:object`; returns traceable RAG citations.
- AI Analysis: `research:object -> analysis:object`; validates citation IDs and
  demotes uncited model “facts” to inference.
- Knowledge Summary: `analysis:object -> markdown:string`; produces a preview.
- Document Writer: `markdown:string -> document:object`; registers dynamically.

Saving is a separate confirmed action and is never an automatic relation side
effect.

## Presentation 1.1

The presentation adds resource/Provider availability, capability and permission
metadata, upstream/downstream links, retrieved sources, per-unit progress,
field-transfer records, errors and degraded state. Topological order comes from
Python.

