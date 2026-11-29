# Weavien 2.2 — Autonomous Workbench

## Purpose

This increment makes an existing real-capability OFES composition useful and
observable as a professional research-to-report task. It does not replace the
editor, CM6, RAG, AIService, FileSystemService, or the existing export system.

## Launch

From the project root:

```powershell
python app.py --ofes-workbench
```

The new switch opens `demos/ofes-gui-lab/workbench.html` in the pywebview
desktop host. The existing `--ofes-lab` continues to open the Durable Autonomy
test lab. Normal startup is unchanged.

## Actual workflow

1. The user enters a research goal in the Knowledge unit.
2. The existing Weavien RAG adapter searches the current indexed knowledge.
3. The configured AI provider analyzes only retrieved snippets.
4. Claims without valid source citation IDs are demoted from facts to inferences.
5. The Summary unit creates a Markdown preview with facts, inferences,
   relationships, open questions, and source locations.
6. The optional Document Writer can be registered as a new independent unit.
7. Compatible relations are discovered from operation contracts. In this
   interactive mode, the initial relations are Proposed, not silently active.
8. The user authorizes each relation with its required permissions before
   the composition can execute.
9. Saving requires an explicit confirmation and uses the existing file service.

## Autonomy and safety

- `require_user_authorization=True` is enabled only for the interactive
  `--ofes-workbench` launch. Existing programmatic callers retain their
  default compatibility behavior.
- The workbench does not edit source files during retrieval or analysis.
- No model output is treated as a fact unless its citation IDs map to retrieved
  source records.
- Document writing is a preview capability; persistent save is a separate
  user-confirmed action.
- The workbench uses existing OFES Coordinator, FunctionalElement,
  CompositionEngine, RAG, AI and file adapters. No new privileged coordinator
  or primitive is introduced.

## Known limitations

- This is a research/report drafting demonstrator, not a general-purpose
  natural-language planner. The task entry is a research goal, and the
  currently available capability set determines the work that can be composed.
- Retrieval is limited to content already indexed by Weavien RAG.
- AI output quality depends on the configured provider/model and source quality.
- The Document Writer currently wraps the generated Markdown as a preview;
  it is not a second generative writing model.
- Windows pywebview GUI and real configured AI provider still require local
  acceptance. Automated tests use explicit mock AI providers for deterministic
  contract checks.

## Validation

The v2.2 tests cover proposal-first authorization, required permission grants,
execution after authorization, optional writer registration, separate writer
relation authorization, and explicit save confirmation.
