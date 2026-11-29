# Weavien 2.0 — Release candidate notes

**Status:** Weavien 2.0 Public Preview, published as GitHub **Pre-release** [`v2.0.0-preview.1`](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1). This is not a stable release or formal open-source release. Runtime version: **2.0**.

The approved preferred Windows candidate is the frozen **90.31 MiB Slim-RC**. It was accepted for the following release scope:

- Markdown-first editing, file open/save, and Workspace recovery.
- Knowledge indexing and search.
- Document import.
- AI collaboration with explicit confirmation and undo.
- Local GGUF inference when a compatible model is available on the user's machine.
- Markdown internal links, including relative paths and heading anchors.

OFES is outside this Windows release scope. These notes do not claim that OFES is complete or has passed acceptance.

## Verification limits

- Cloud API testing: **BLOCKED**; no real credentials were supplied.
- Clean Windows machine testing: **NOT TESTED**.
- Local GGUF inference was tested on the current Windows machine with a locally available model; the model is not bundled in the candidate ZIP.

## Candidate and fallback

- Preferred download: [Weavien-2.0-Windows-x64-Slim-RC.zip](https://github.com/forrest-lan/Weavien/releases/download/v2.0.0-preview.1/Weavien-2.0-Windows-x64-Slim-RC.zip) — 94,694,229 bytes; SHA-256 `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96`.
- Checksum file: [Weavien-2.0-Windows-x64-Slim-RC.zip.sha256](https://github.com/forrest-lan/Weavien/releases/download/v2.0.0-preview.1/Weavien-2.0-Windows-x64-Slim-RC.zip.sha256).
- Rollback backup: `release/Weavien-2.0-Windows-x64.zip` — 246,973,897 bytes; SHA-256 `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0`.

The Preview License remains unchanged. The package is attached to a pre-release, not a stable release. Public source visibility does not grant unrestricted redistribution or modification rights.
