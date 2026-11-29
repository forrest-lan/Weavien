# Cleanup 10 — Runtime interface consolidation

## Verified baseline

- Cleanup 10.1 consolidated the built-in plugin install/activation manifest.
- Cleanup 10.2 added guarded external Markdown file synchronization. The user confirmed on Windows that clean documents update automatically and dirty local edits are preserved with a conflict notice.
- Cleanup 10.3 makes the synchronization read side-effect-free after review found background polling reused the user-facing open endpoint, which also updates recent-file history.

## Decisions

- `NativeShellAPI`: KEEP as a fixed pywebview transport contract; one-line forwarding methods are intentional.
- `RuntimeBridge`: KEEP separate from the shell transport; it aggregates host capabilities and event queues.
- `ExtensionRegistry` and `PluginRuntime`: KEEP separate; content extensions and product plugins have different ownership.
- `app.py`: KEEP as composition root; built-in plugin declarations remain a single ordered `plugin_specs` list.
- `build_export_plugin`: KEEP compatibility entry point until all potential callers are audited.
- `runtime.commands.CommandRegistry`: KEEP as a documented legacy `HostRuntime` public surface; do not add product commands to it. New product commands belong to `PluginRuntime`. See `docs/LEGACY_RUNTIME_COMMANDS.md`.
- Image asset plugin: KEEP independent from the composition root and document kernel.
- External file synchronization: polling is a shell coordinator; file signature/read is host I/O; guarded Source replacement remains in Document Protocol/workspace.

## Cleanup 10.3 change

- Added `read_markdown_text` as a side-effect-free host read endpoint.
- Background polling no longer calls the user-facing `open_markdown` operation and therefore does not perturb Recent Files ordering.
- Added tests covering multi-document target isolation, active-tab stability, unrelated dirty documents, and the read-only read endpoint.

## Cleanup 10.4 audit decision

A source-wide reference check confirms that the legacy `HostRuntime.commands` path is not used by current built-in product plugins or Shell command rendering, but it is still instantiated by `HostRuntime` and exported from `runtime.__init__`. It is therefore not safe to delete as dead code without a compatibility decision. The boundary is now explicitly documented; no runtime behavior was changed by this audit.

## Verification limits

Automated checks do not replace Windows GUI regression testing. The latest endpoint adjustment should be retested in the desktop app before promoting Cleanup 10.3 as a verified baseline.

## Cleanup 10.7 candidate

- Combined the recent-file side-effect deduplication into `_remember_recent_result`, shared by successful open/save/save-as/create operations. Background polling continues to use `read_markdown_text` and remains side-effect-free.
- Removed the internal renderer forwarding alias `concealSourceIfOutside`; its only application-code caller now calls `syncInteractionVisibility` directly. No remaining application JS references were found.
- Added contract tests for result identity and recent-file side-effect conditions.
- These changes are candidates pending Windows GUI regression; do not promote the package solely on automated tests.

## Cleanup 10.22 release audit

- The 10.21 package contained generated Python bytecode and test cache directories despite existing ignore rules. These were removed from the release input; no runtime source files were changed for this hygiene pass.
- Full automated checks on the 10.21 source: `pytest` 41 passed / 3 subtests passed; Python AST 99 files passed; JavaScript syntax 719 files passed.
- Reconfirmed that fixed `NativeShellAPI` forwarding methods are transport contract, not accidental duplicate business logic; `RuntimeBridge`, legacy `CommandRegistry`, and `build_export_plugin` compatibility entry points remain pending explicit compatibility evidence before deletion.
