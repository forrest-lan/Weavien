# Weavien 2.0 Public Preview publication notes

The desktop application source is published at [forrest-lan/Weavien](https://github.com/forrest-lan/Weavien). The website and user documentation are published from the separate [Weavien-Public-Homepage-flat](https://github.com/forrest-lan/Weavien-Public-Homepage-flat) repository through GitHub Pages.

## Preview terms

This is a **Public Preview**, not an open-source release. The root `LICENSE` is the restrictive Weavien Preview 1 License. Public visibility does not grant unrestricted redistribution, modification, sublicensing, or commercial-use rights. Third-party components retain their own licenses; see `THIRD_PARTY_NOTICES.md`.

## Application and Windows package

- Runtime version: **2.0**.
- The preferred Windows candidate is the 90.31 MiB Slim-RC. Its SHA-256 is `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96`.
- It is published as the GitHub **Pre-release** [`v2.0.0-preview.1`](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1), not as a stable release. The complete ZIP and `.sha256` file are attached.
- Accepted Windows GUI scope: Markdown editor, Workspace, Knowledge, document import, AI collaboration with confirmation/undo, local GGUF inference, and Markdown internal links.
- OFES is outside this Windows release scope and is not represented as complete or accepted.
- Cloud API testing is blocked pending real credentials. Clean Windows machine testing has not been performed.

The source README and website link directly to the pre-release ZIP. The full checksum and validation records are in `RELEASE_SHA256.tsv`, `RELEASE_ASSETS.md`, and `WEAVIEN_2.0_PUBLIC_PREVIEW_FINAL_REPORT.md`.
