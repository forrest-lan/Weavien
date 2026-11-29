# Architecture 11.1 — Unified Plugin Model

**Core asset:** text/Markdown Source with document identity, revision, metadata,
workspace, and controlled operations. GUI and editing implementations do not own
canonical Source.

**Plugin:** one `Plugin` class + `PluginManifest` contract, governed by one
`PluginRuntime`. All feature plugins and the built-in Markdown parser/presenter
use this same installation, activation, and cleanup path.

**Contribution:** a typed capability owned by a running plugin. A `ContentRegistry`
keeps structural parsers, presentation handlers, and interaction handlers, while
runtime-managed registries keep command, panel, renderer, service, tool, and
integration contributions. None is a second lifecycle authority.

**Adapters:** pywebview is a desktop host adapter; CodeMirror is an editor
adapter; renderer output is derived. JS shell menus invoke capabilities/commands
and are not an additional Python plugin runtime.

**Import:** the File > Import submenu offers DOCX/DOCM and PDF **to notes**.
Knowledge references are managed through the knowledge plugin's folder workflow.

**Constraints:** keep editor transaction semantics, unsaved-change protection,
revision tracking, existing user files, and local SQLite knowledge stores intact.
