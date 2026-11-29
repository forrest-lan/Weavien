# Architecture 11 Migration Report

## Completed migration

- Removed the dual lifecycle path in which content bundles were installed by
  `ExtensionRegistry` while product plugins were managed by `PluginRuntime`.
- `PluginRuntime` now normalizes both `ExtensionPlugin` and `ExtensionBundle`, owns
  their manifests and dependency graph, and applies identical activation cleanup.
- `ExtensionRegistry` now stores only typed parser/presentation/interaction
  contributions and exposes no public install or manifest catalog.
- Markdown is installed and activated through Runtime before presentation and
  interaction services are composed.
- Protocol extension discovery now reads the unified Runtime catalog. The older
  `content` and `product` response fields remain as projections for compatibility.
- Knowledge UI was moved out of `js/shell`; knowledge menu behavior is declared by
  the panel contribution and dispatched through the generic command interface.
- Added headless Source recovery, content lifecycle/reactivation, activation
  rollback, plugin independence, and core dependency-boundary regression tests.

## Compatibility

Source/revision semantics, recovery JSON, settings, SQLite knowledge databases,
CodeMirror input/selection/undo, renderer contracts, existing command IDs, panel
ID, Agent tool IDs, and pywebview bridge methods remain unchanged. No user data is
deleted or migrated. Runtime shutdown detaches resources but does not remove data.

The Python return shape of `build_application` retains the typed registry in its
second position for callers that inspect presentation contracts; that object is a
projection/store, not lifecycle authority.

## ADR-011

Decision: keep typed registries as internal Runtime resources rather than replacing
them with an untyped global map. This preserves stable parser/presentation ports
while eliminating their independent identity and lifecycle. The alternative—a
wrapper around both managers—was rejected because it would preserve two truths.


## Architecture 11.1 contract consolidation

- Replaced the dual `ExtensionBundle` / `ExtensionPlugin` declarations with the
  single `Plugin` class, and centralized `PluginManifest`, `PluginContributions`,
  `PluginType`, and `PluginCapability` in `weavien/contracts/plugin.py`.
- `ContentRegistry` is now exclusively a typed contribution store called from
  `PluginRuntime`; Markdown registers through the same `Plugin` type as business plugins.
- Replaced obsolete names in Python call sites and architecture tests; no second
  plugin installation entry point or permanent compatibility aliases remain.
- File > Import became a submenu containing only note conversion actions.
- File selection distinguishes PDF from DOCX/DOCM, and the separate knowledge
  source folder flow remains intact. The optional MarkItDown dependency and
  actual Windows GUI operation still require verification on the target machine.

## Architecture 11.1 startup correction

`app.build_application()` was still returning the legacy `extensions` variable after renaming the content contribution registry to `content_registry`. The return now uses the actual registry instance, and a composition-root regression test protects this startup path.
