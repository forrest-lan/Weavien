# Weavien 2.4.5 — Natural-language query intent fix

## Root cause

The CJK concept segmenter treated question-intent phrases (for example `是什么`) as evidence concepts. `_relevance()` requires every extracted CJK concept to occur in the indexed source. Therefore a query like `weavien是什么` required both `weavien` and the literal phrase `是什么` to occur in the same indexed document/chunk. This rejected relevant Weavien documents that describe the product without using that exact question phrase.

## Fix

- Added common Chinese interrogative / request phrases to the CJK query stopword set.
- Kept meaningful ASCII terms and domain concepts as evidence requirements.
- Preserved strict multi-concept coverage; this does not loosen matching for queries such as `知识库检索`.
- Added regression tests at LocalKnowledgeService and mixed RagBridge diagnostic levels, asserting a real note citation and original file path.

## Validation

- Focused retrieval regressions: 9 passed.
- Python full suite: 493 passed, 1 skipped, 57 subtests passed.
- Node full suite: 86 passed, 0 failed.
- Python compileall: passed.

## Scope

This is a retrieval query-intent correction only. It does not change workspace selection, workspace indexing, external source registration, source permissions, citation contracts, or OFES composition relationships.

Daily source launch remains `py app.py`.
