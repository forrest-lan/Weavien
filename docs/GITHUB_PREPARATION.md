# GitHub source snapshot

## Baseline

On 2026-10-30, the user selected the complete Weavien Host Bridge PoC5 source snapshot as the new working baseline. The visible application version remains v0.7.0 Preview 2; this baseline decision does not claim a final release or alter the application's feature code.

The snapshot includes the optional host-bridge transport, workspace and template-window fixes, bilingual README files, and a GitHub Pages homepage with an Actions deployment workflow. Normal startup still uses HTTP transport. `启动-Weavien-Bridge.bat` selects the no-local-HTTP path.

## Build and publication flow

- Extract the complete source ZIP at the project root.
- Preserve an existing `.venv-build` when refreshing the source. `build_windows.bat` now prefers `WEAVIEN_BUILD_PYTHON`, then `.venv-build`, `.venv`, and finally `python` from `PATH`.
- The build entry point does not download dependencies or create a new environment. It builds with `Weavien.spec`, verifies the onedir package and writes a Windows ZIP under `release/`.
- GitHub Pages publishes only `website/` through `.github/workflows/pages.yml`. A public repository still exposes all committed source files and documents.

## Release limits

- The current `LICENSE` is a restrictive preview evaluation license, not an open-source license. Do not advertise the repository as open source until the copyright holder chooses and applies a public license.
- The WeChat and Alipay images are labeled non-payment placeholders. Replace and verify them before enabling real support links.
- This workspace cannot validate a Windows build, WebView2 behavior or local GGUF inference. The current source is a baseline, not proof that a newly built portable ZIP has passed those checks.
- Preserve third-party notices and the bundled offline frontend assets.
