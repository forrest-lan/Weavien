# Weavien 2.0 — Public Preview

**A local-first Markdown editor and AI-powered personal knowledge workspace for Windows.**

Weavien is a Windows desktop workspace centered on Markdown, combining writing, workspaces, local knowledge management, document import, and AI collaboration.

[简体中文](README.zh-CN.md) · [Architecture](docs/START_HERE.md) · [Windows build](docs/WINDOWS_BUILD.md)
[Website](https://forrest-lan.github.io/Weavien-Public-Homepage-flat/) · [Windows x64 download](https://github.com/forrest-lan/Weavien/releases/download/v2.0.0-preview.1/Weavien-2.0-Windows-x64-Slim-RC.zip) · [All release files](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1)

**Quick links:** [User guide](website/docs/USER_GUIDE.zh-CN.md) · [Markdown syntax](website/docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md) · [Quick start](website/docs/QUICK_START.zh-CN.md)

## Main features

- Markdown editing, saving, tabs, and internal links with heading anchors.
- Workspace recovery and local Knowledge indexing/search.
- Document import.
- AI collaboration with explicit confirmation and undo.
- Optional local GGUF inference; model weights are not included.

## Install on Windows

Download the complete x64 ZIP above, extract all files, then run `Weavien/Weavien.exe` from the extracted directory. Keep the bundled runtime files together; do not extract only the EXE. See the [release page](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1) for the checksum and release notes.

This is a **Public Preview**. Cloud API testing is **BLOCKED** pending credentials, clean Windows machine testing is **NOT TESTED**, and OFES is outside this release scope.

## Status

The interface and most user documentation are currently in Chinese. English documentation does not imply an English UI. Windows packages must be built and tested on Windows.

## Features

- Markdown source editing, tabs, workspace navigation, outline and search.
- Modifier-click navigation for relative Markdown links and heading anchors.
- Local images, math, Mermaid and mind maps; source-first table editing.
- DOCX export, document review and Chinese official-document formatting.
- Optional local GGUF inference through llama-cpp-python, without a separate llama-server process. Model weights are not included.

## Run from source

Use a writable directory and Python 3.11 or 3.12 (64-bit recommended for Windows dependencies).

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install "pywebview>=6,<7" "python-docx>=1.1,<2" "reportlab>=4,<5" "Send2Trash>=1.8,<3"
python app.py
```

For the browser fallback: `python app.py --browser`. Desktop integration depends on the host OS. See [optional dependencies](requirements.txt) for import, local AI and SVG support. Install a llama-cpp-python build matching your machine separately; select a local GGUF model in settings. Basic editing does not require AI.

Configuration and runtime data are created locally. A sanitized AI configuration template is provided at `config/ai.example.json`; copy it to `config/ai.json` if needed. Never commit personal documents, model weights, credentials or knowledge databases.

## Develop and build

```sh
python -m pip install pytest
python -m pytest -q
```

Use `build_windows.bat` on Windows. Create a fresh environment from [requirements-build.txt](requirements-build.txt) when needed; see the [build guide](docs/WINDOWS_BUILD.md). Offline frontend dependencies are included under `public/`; retain required third-party notices. Architecture boundaries and CM6 ownership are documented in [START_HERE](docs/START_HERE.md).

## License and publication status

This repository is published as a **Public Preview** under the restrictive preview evaluation terms in [LICENSE](LICENSE). It is **not an open-source release** and does not grant unrestricted redistribution, modification, sublicensing, or commercial-use rights. Do not describe it as freely redistributable. Third-party components retain their own licenses: see [notices](THIRD_PARTY_NOTICES.md).

See [preparation report](docs/GITHUB_PREPARATION.md) for publication scope and validation limits. The preferred 90.31 MiB Slim-RC is published on the [v2.0.0-preview.1 pre-release](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1). Cloud API testing is blocked pending real credentials, and clean-machine Windows testing has not been performed.

## Workspace tree candidate

This snapshot combines the missing-source-module packaging fix and the folder tree. See [workspace notes](docs/WORKSPACE_TREE.md) for file operations and Windows validation requirements. Safe deletion needs Send2Trash; it never falls back to permanent removal.

## Startup and host bridge

Run `python app.py --transport bridge --no-debug` for desktop operation
without a local HTTP server. Normal startup still uses HTTP transport. Both
modes use this source snapshot. Prebuilt UI assets are included; Node is only
needed after frontend changes. See the [host bridge notes](docs/HOST_BRIDGE_POC.md).


## OFES research code (outside this Public Preview's Windows release scope)

OFES research source and explicit research entrypoints remain in this repository. OFES is outside the current Windows release scope and is not represented as complete or accepted for this release. The standard `python app.py` desktop startup does not load the OFES experimental runtime.


## License status

This source tree currently includes the Weavien Preview 1 License. The repository's public visibility is for preview evaluation; the license restricts redistribution and modification and is not an open-source license. No open-source permissions are implied. Third-party components retain their own licenses.

## Release preparation

The current application version identifier is `2.0` (`weavien.__version__`). The Windows executable has no embedded Windows file-version metadata. Windows packages, user documentation, and website materials must be reviewed against the exact release candidate before publication.


## User documentation

- [Complete user guide](website/docs/USER_GUIDE.zh-CN.md)
- [Markdown syntax and Weavien markers](website/docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md)
- [Quick start](website/docs/QUICK_START.zh-CN.md)

## Release status

The application source identifies itself as version 2.0. The Windows package is a **Public Preview pre-release**, not a stable release or formal open-source release. The repository retains a restrictive Preview License; no open-source redistribution or modification permission is granted by this README.
