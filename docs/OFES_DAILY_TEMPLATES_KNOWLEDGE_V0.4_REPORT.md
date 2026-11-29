# OFES v0.4 — Daily Templates and Knowledge Elements

Date: 2026-11-07
Base: Weavien 2.0 OFES v0.3.2 Daily Workbench CM6 fix2.

## Goal

Bring the existing Daily Template and Knowledge Discovery services into OFES as autonomous functional elements without rewriting their internal implementations or changing their UI.

## Implemented

### `weavien.daily_templates`
- `daily_templates.list`: lists built-in and user-owned Markdown templates.
- `daily_templates.read`: reads a template by stable ID and returns its content, name, origin flag and path.
- Delegates to the existing `DailyTemplateService`; built-in templates remain protected and user templates remain independent Markdown files.

### `weavien.knowledge`
- `knowledge.discover`: read-only related-source retrieval.
- Accepts either the existing `RagBridge`/`RagService` retrieval interface or `LocalKnowledgeService.search`.
- Returns source title, original path, snippet and source kind; it does not edit source files or mutate the index.

### Runtime registration
- `build_weavien_ofes_runtime` now accepts optional `daily_template_service` and `knowledge_service`.
- When supplied, each service is adapted, registered with the existing coordinator, endpoint directory and registry.
- When omitted, the original document/AI/storage runtime is unchanged.
- Both elements retain independent invocation and lifecycle; no new database, editor, filesystem implementation or UI surface is introduced.

## Changed files
- `weavien/ofes/weavien_adapters.py`
- `tests/ofes/test_weavien_adapters.py`

## Tests
- OFES tests: 17 passed.
- Daily Template / Knowledge Discovery / RAG plugin targeted tests: 16 passed.
- JavaScript suite: 62 passed.
- Python syntax compilation: passed.

## Boundaries not yet implemented
- No cross-element Daily Knowledge Briefing composition is activated yet.
- No new GUI or settings UI was added.
- Windows GUI and packaged EXE have not been tested/rebuilt.
- Remote endpoint transport, provider identity, distributed cancellation and compensation remain outside this milestone.

## Architecture decision
Daily Templates and Knowledge are now independently addressable OFES elements. The next step is to establish an explicitly authorized relationship and test a real knowledge-to-daily-plan workflow. Their internal services remain authoritative; OFES only adapts their externally visible capabilities.
