# Weavien 2.2.0 — Autonomous Workbench

## Delivery intent

Move OFES from infrastructure verification toward a concrete user-facing
capability: a research-to-report workbench that composes existing Weavien
knowledge retrieval, configured AI analysis, evidence summary, optional
AI-assisted report drafting, and the existing file service.

## User entry

```powershell
python app.py --ofes-workbench
```

The existing `--ofes-lab` entry remains dedicated to the Durable Autonomy
visible test lab. Normal editor startup remains unchanged.

## What the user can see

- Available autonomous units, their capabilities and provider/resource state.
- Proposed and active relations, operation contracts, field mappings and
  requested permissions.
- Per-relation authorization controls.
- The generated research summary and source list.
- Facts, model inferences, and open questions separately.
- Optional Document Writer registration and a separate relation proposal.
- AI drafting status and citation-marker preservation result.
- Explicit report-save confirmation.

## Real execution path

`RAG Knowledge → AI Analysis → Knowledge Summary → optional AI Document Writer`

The first three capabilities are existing Weavien adapters. The optional
writer uses the configured AI service to polish the summary while preserving
the existing `[N#]` source markers. If the writer drops, invents, or otherwise
changes the marker set, or if the AI call fails, it falls back to the original
deterministic summary and records the reason.

The writer is a separate FunctionalElement and is not auto-registered into the
composition until requested. In the interactive launch, all initial relations
remain Proposed. Each relation must be validated, explicitly authorized with
its required permissions, and activated before execution. Saving remains a
separate confirmed operation through the existing file service.

## Production changes

- `app.py`: added `--ofes-workbench`; interactive launch requests explicit
  authorization and routes to the dedicated workbench.
- `weavien/interfaces/http_runtime.py`: separate route for the new page.
- `weavien/ofes/real_capabilities.py`: proposal-first mode, correct permission
  grant forwarding during relation authorization, and optional AI-assisted
  report writer with citation marker preservation/fallback.
- `demos/ofes-gui-lab/workbench.*`: dedicated user-facing workbench.
- Tests and documentation added.

No changes to CM6, DocumentAPI, RAG internals, AIService internals,
FileSystemService internals, PluginRuntime, or the existing export subsystem.
No new privileged coordinator or base primitive.

## Verification performed

- Focused workbench / real-capability / v1.7 / host bridge tests: 17 passed.
- Composition engine / autonomy security / resilience / capability registry /
  recovery tests: 26 passed.
- Durable visible lab and 2.1.2 durability tests: 8 passed, 1 deselected
  (fresh ProcessElement handshake test is excluded from this batch).
- Python source compilation: passed for changed runtime modules.
- JavaScript syntax: passed for the new workbench and durable lab scripts.
- HTTP server served the workbench page with status 200.
- A broader OFES regression batch exceeded the execution environment's
  50-second limit; it is not claimed as passed.

## Not yet verified

- Windows pywebview GUI interaction.
- Real configured local or remote AI model report drafting.
- Windows onedir / portable packaging.
- End-to-end test against a user's actual RAG index and workspace.

Automated AI drafting tests use explicit mock providers. The UI is backed by
real adapters in the desktop app, but output quality depends on indexed
sources and the configured model.

## Rollback

Restore the unchanged `Weavien-2.1.2-OFES-Visible-Test-Lab.zip`. The 2.2.0
changes are additive and the previous durability lab page and launch switch
remain present.
