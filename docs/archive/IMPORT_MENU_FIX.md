# Architecture 11.1 — Import/Export menu follow-up

- File menu groups **Import** immediately before **Export**, with identical nested menu presentation.
- Import only creates editable Markdown notes from DOCX/DOCM or PDF. Knowledge-source ingestion remains within the Knowledge plugin.
- Conversion uses Microsoft's open-source `markitdown` package (`MarkItDownImportService`); no second converter was added.
- File selection, conversion, cancellation, and failures now provide visible progress or actionable errors (including a missing dependency warning).
- Optional dependency (in the same Python interpreter running `app.py`): `python -m pip install "markitdown[docx,pdf]>=0.1.9,<0.2"`.
- Old .doc and .wps formats are not directly supported: save as .docx first. Image-only PDFs may need OCR and can report no extracted text.
- Python tests: 81 passed, 1 skipped, 37 subtests. JS syntax checks: passed.
- Windows GUI file-dialog/conversion round trip not tested in this environment.
