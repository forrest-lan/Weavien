# Weavien

**Application version: Weavien 2.0.** The daily `python app.py` startup retains Markdown writing, Daily Workbench, Workspace, Knowledge, AI assistant, plugins, and exports without loading the OFES experimental runtime. OFES source, tests, and research documents remain available to the explicit research entrypoints.
A local-first Markdown writing and knowledge workspace with optional local AI.

[简体中文](README.zh-CN.md) · [Architecture](docs/START_HERE.md) · [Windows build](docs/WINDOWS_BUILD.md)
[GitHub Pages homepage](docs/GITHUB_PAGES.md)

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

The existing [LICENSE](LICENSE) is a restrictive preview evaluation license. This snapshot is **not yet an open-source release**. A public open-source license must be chosen by the copyright holder before announcing it as open source. Third-party components retain their own licenses: see [notices](THIRD_PARTY_NOTICES.md).

See [preparation report](docs/GITHUB_PREPARATION.md) for scope, validation and remaining release work.

## Workspace tree candidate

This snapshot combines the missing-source-module packaging fix and the folder tree. See [workspace notes](docs/WORKSPACE_TREE.md) for file operations and Windows validation requirements. Safe deletion needs Send2Trash; it never falls back to permanent removal.

## Startup and host bridge

Run `python app.py --transport bridge --no-debug` for desktop operation
without a local HTTP server. Normal startup still uses HTTP transport. Both
modes use this source snapshot. Prebuilt UI assets are included; Node is only
needed after frontend changes. See the [host bridge notes](docs/HOST_BRIDGE_POC.md).


## OFES 2.2 Autonomous Workbench

Launch the desktop research-to-report workflow with `python app.py --ofes-workbench`.
It composes the existing RAG and AI capabilities, displays proposed relations and
permissions, requires explicit relation authorization, and requires separate
confirmation before saving a report. The durable-runtime test lab remains
available with `python app.py --ofes-lab`.


## License status

This source tree currently includes the Weavien Preview 1 License. It restricts redistribution and modification and is not an open-source license. No public source release or open-source permissions are implied until the copyright holder selects and authorizes a replacement license. Third-party components retain their own licenses.

## Release preparation

The current application version identifier is `2.0` (`weavien.__version__`). The Windows executable has no embedded Windows file-version metadata. Windows packages, user documentation, and website materials must be reviewed against the exact release candidate before publication.


## User documentation

- [Complete user guide](website/docs/USER_GUIDE.zh-CN.md)
- [Markdown syntax and Weavien markers](website/docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md)
- [Quick start](website/docs/QUICK_START.zh-CN.md)

## Release status

The application source identifies itself as version 2.0. No formal public release is represented by this preparation. The repository currently retains a restrictive Preview License; no open-source redistribution or modification permission is granted by this README.
