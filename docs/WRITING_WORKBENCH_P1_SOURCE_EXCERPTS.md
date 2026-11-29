# Weavien Writing Workbench P1 — Source excerpts

- Folder search results retain click-to-navigate.
- **复制摘录** copies a Markdown blockquote plus the source relative path and line number, without opening the source file.
- **插入正文** applies the same excerpt to the document active when the search dialog was opened. The edit is applied through the existing CM6 adapter (`editor.applyChanges`) and remains undoable.
- The insertion checks document identity and insertion offsets; it does not create a second editor, document store, or plugin mechanism.
- Search snippets are previews, not guaranteed complete source paragraphs. For longer citations, open the source file and inspect the original.
- No changes to backend search, file tree, AI provider, or document format parser.

## Verification

- `python -B -m pytest -p no:cacheprovider tests -q`: 245 passed, 1 skipped, 57 subtests passed.
- `node --test tests/*.test.cjs`: 15 passed.
- Windows GUI manual verification pending: search results, clipboard fallback, insertion in source document, undo, and document switch while dialog is open.
