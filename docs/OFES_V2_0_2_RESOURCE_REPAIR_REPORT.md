# OFES v2.0.1 Governance Repair Report

Date: 2026-11-08

## Scope

This repair addresses the first three high-priority findings from the OFES v2.0 source audit:
1. Mandatory relation validation and authorization state transitions.
2. Permission requirements derived from both endpoint contracts and enforced during invocation.
3. Composition-scoped topology and execution.

No existing business service was replaced. CodeMirror 6, DocumentAPI, DocumentWorkspace, FileSystemService, AIService, RagBridge/RagService, PluginRuntime, FormatParserRouter, OfficeExportService and ExportRegistry remain the authority interfaces.

## 1. Relation lifecycle is now fail-closed

The permitted activation path is:

`PROPOSED -> VALIDATING -> AUTHORIZED -> ACTIVE`

- `activate_relation()` rejects every state except `AUTHORIZED`.
- `authorize_relation()` rejects every state except `VALIDATING`.
- `validate_relation()` rechecks both endpoint operation contracts immediately before authorization.
- `establish_relation()` is a convenience method that executes the same mandatory sequence; it does not bypass any state.
- Existing resume behavior revalidates and reauthorizes before reactivation.
- Internal callers were updated to use the strict path or the explicit resume path.

The legacy `authorized=True` argument remains as a compatibility confirmation flag, but it is no longer sufficient to activate a relation.

## 2. Permission requirements are contract-derived

A relation's `required_permissions` is now the union of:
- `RelationSpec.permissions`
- source element manifest permissions
- source operation permissions
- target element manifest permissions
- target operation permissions

Authorization fails if any required permission is missing. `CompositionEngine` no longer forwards caller-supplied permissions as authority. For each selected element operation, it constructs the invocation permission set only from grants on active relations in the selected composition that connect that exact operation.

This closes the earlier gap where a caller could supply a permission set in `InvocationContext` without a corresponding relation grant.

### Security limitation retained

`authorized_by` is still an actor identifier string supplied by the caller. The current runtime has no independent identity provider or signed authorization credential, so this repair enforces lifecycle and permission consistency but does not claim cryptographic identity authentication or non-repudiation. A future identity/consent provider must issue verifiable grants at the application trust boundary.

## 3. Composition isolation

- `active_relations()` and `topology()` now filter by `composition_id`.
- Missing `RelationSpec.composition_id` maps to the explicit `"default"` composition for backward compatibility; it no longer falls back to `purpose`, which could split one workflow into unrelated graphs.
- `execute()` accepts an explicit `composition_id`, or takes it from `InvocationContext.composition_id`, otherwise uses `"default"`.
- Conflicting explicit and context composition IDs are rejected.
- Relation intake, graph ordering, data transfer, invocation permissions and outputs are scoped to the selected composition.

A shared Element can still participate in multiple compositions, but those compositions do not inherit each other's relation edges or grants.

## Tests

New regression coverage:
- Activation cannot skip validation or authorization.
- Authorization cannot occur before validation.
- Endpoint operation and manifest permissions are included in relation requirements.
- Incomplete grants are rejected.
- A shared element can participate in two composition graphs without merging their topology.
- Execution of one composition excludes the other composition's nodes and edges.

Validation run:
- OFES tests excluding process-provider startup tests: **65 passed, 1 deselected**.
- The process-provider tests were separately attempted but failed during worker startup with `process_element_timeout` in this execution environment. This is not counted as a pass and requires a separate environment/transport investigation.
- WebView2 GUI acceptance, real cloud/GGUF model testing, and Windows onedir packaging remain unverified.

## Remaining work

This repair does not yet implement the full Resource Lease manager or the complete failure-recovery/drain guarantees identified in the audit. In particular, relation-local `leases` remain metadata rather than resource handles with registered release callbacks. These are the next repair batch and should not be described as completed.

## Baseline and rollback

The original uploaded `Weavien-2.0-OFES-full-functional-extraction-source.zip` remains unchanged and is retained in the release directory as the rollback source. This archive is a new candidate repair build, not a final release or GUI-accepted baseline.
