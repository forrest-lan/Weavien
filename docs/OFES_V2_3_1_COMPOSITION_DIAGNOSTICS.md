# Weavien 2.3.1 — Composition Failure Diagnostics Hotfix

## Trigger
The supplied runtime screenshot showed that the composition was marked ready,
but execution failed at `unit.analysis / analysis.run`. The UI only displayed
the generic CompositionExecutionError wrapper and hid the underlying node error
stored in the execution detail.

## Changes
- Preserve the failed CompositionExecution trace in the workbench's last
  execution state instead of leaving only the generic error wrapper.
- Expose the failing node's underlying error, operation, and attempt count in
  the workbench UI.
- Log the root cause in the workbench event trace.
- Check AIService.chat's explicit `{ok: false}` result before attempting to
  parse a response.
- When the model returns malformed/non-JSON analysis output, raise a clear
  `ai_analysis_invalid_json` error with a bounded response preview.
- No new AI runtime, RAG, registry, coordinator, or permission system.

## Validation
- `tests/ofes/test_v18_real_capabilities.py`
- `tests/ofes/test_v23_capability_gateway.py`
- `tests/ofes/test_v22_autonomous_workbench.py`
- Result: 14 passed.
- Node syntax check performed on changed renderer and workbench JS.
- This hotfix improves diagnosis and error visibility; it does not claim to
  have proven the user's exact provider/model failure. The real underlying
  error will be visible on the next execution.

## Next diagnostic step
Run the same task once. Capture the displayed root-cause message. If it reports
provider failure, investigate model configuration/runtime; if it reports
invalid JSON, adjust the analysis prompt/structured-output handling for the
configured model; if it reports empty knowledge sources, inspect the actual
RAG retrieval scope/index.
