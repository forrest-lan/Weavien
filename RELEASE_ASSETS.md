# Weavien 2.0 — Local release assets

The source repository and website have been published as a **Public Preview** under the existing Preview License. The Windows candidate is published as the GitHub **Pre-release** [`v2.0.0-preview.1`](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1), not as a stable release. The Preview License remains unchanged and does not authorize unrestricted redistribution.

Application version: **2.0**. The user has approved the 90.31 MiB Slim-RC as the preferred Windows release candidate for the following scope: Markdown editing, Workspace, Knowledge, document import, AI collaboration with undo, local GGUF inference, and Markdown internal links.

| Role | Artifact | Size | SHA-256 | Status |
|---|---|---:|---|---|
| **Preferred Windows candidate** | `C:\Weavien-Package-Slimming-Experiment-20261129\Weavien-2.0-Windows-x64-Slim-RC.zip` | 94,694,229 B (90.31 MiB) | `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96` | Uploaded unchanged to the `v2.0.0-preview.1` Pre-release |
| Windows fallback backup | `release/Weavien-2.0-Windows-x64.zip` | 246,973,897 B (235.53 MiB) | `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0` | Preserved as rollback candidate; not modified |
| Legacy-name duplicate | `release/Weavien-v1.0.0-Windows-x64.zip` | 246,973,897 B (235.53 MiB) | `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0` | Preserved unchanged; same SHA-256 as fallback backup, not the preferred candidate |
| Accepted flat source ZIP | `release/Weavien-2.0-Final-Source.zip` | 13,531,440 B | `5FB1EBF3DB1B8E575A8233ED28366349766C596691BBFE11DBB982ECB41AA70E` | Preserved; not updated or included inside another archive |

The Slim-RC is a PyInstaller one-folder distribution ZIP, not a standalone EXE. Its archive contains `Weavien/Weavien.exe` and the required `_internal` runtime. Do not extract only the EXE for distribution.

## Acceptance scope and limits

- Markdown editor, Workspace recovery, Knowledge indexing/query, document import, AI confirmation/undo, local GGUF inference, and Markdown internal links: GUI acceptance recorded as PASS in `WEAVIEN_SLIM_RELEASE_ACCEPTANCE.md`.
- OFES is **out of scope** for this Windows release. This does not claim OFES implementation or acceptance is complete or passed.
- Cloud API testing: **BLOCKED** because no real API credentials were supplied.
- Clean Windows machine testing: **NOT TESTED**.
- The Preview License is retained. The source, website, and Windows candidate are public as a Preview; no stable Release or unrestricted modification/redistribution rights are granted.

See `RELEASE_SHA256.tsv` for the local checksum inventory and `WEAVIEN_2.0_FINAL_HANDOFF.md` for the final handoff summary.
