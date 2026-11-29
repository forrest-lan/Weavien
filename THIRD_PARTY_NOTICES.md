# Third-party components / 第三方组件说明

本预览包包含或可使用下列第三方软件。每个组件的版权和许可证由其权利人保留，**Weavien 许可证不覆盖这些组件**。

| Component | Purpose | Evidence / Where to verify |
|---|---|---|
| CodeMirror 6 and extensions | Markdown editor runtime | https://codemirror.net/ ; bundled in `public/codemirror/` |
| KaTeX | Math display | `public/vendor/KATEX-LICENSE.txt` (MIT license text) |
| Mermaid and associated bundled assets | Offline diagrams | https://github.com/mermaid-js/mermaid ; `public/vendor/mermaid/` |
| pywebview (optional) | Windows GUI host | https://pywebview.flowrl.com/ ; supplied by recipient's Python environment or Windows EXE build |
| python-docx (optional) | Word document export | https://python-docx.readthedocs.io/ ; optional Python environment |
| llama-cpp-python (optional) | Local inference | https://github.com/abetlen/llama-cpp-python ; optional Python environment |

**Release compliance gate (not completed):** The supplied Mermaid asset directory contains bundled transitive code. A thorough component/version inventory and exact license/notice file collection is required before claiming a fully license-cleared public binary release. The CodeMirror build bundle also needs its component notices checked. This document is an inventory pointer, **not a representation that all required third-party notices have been collected.** Do not strip license headers or third-party notices in later packaging.

## Host bridge PoC resource bundle

The experimental host-bridge assets include Mermaid 11.12.2's official
single-file distribution (MIT), the same Mermaid version as the existing
chunked renderer. Its license is retained at
`public/bridge/vendor/MERMAID-LICENSE.txt`. The prebuilt UI embeds the existing
CodeMirror, KaTeX and application code; their original notices still apply.
The development-only esbuild bundler is not required to run the application.

## Material Symbols

Material Symbols Rounded icons, copyright Google, Apache License 2.0. Selected SVG paths are embedded in `js/shell/ui_icons.js`; license and provenance: `public/vendor/material-symbols/`. No icon font or network dependency.
