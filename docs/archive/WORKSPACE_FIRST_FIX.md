# Workspace-first adjustment

- Renamed the sidebar's `文件` tab to `工作空间`.
- Removed the `当前目录` shortcut so there is one explicit workspace entry point.
- When no workspace is selected, the panel no longer lists the host's fallback/current directory as workspace content.
- Creating a workspace file now requires an explicitly selected workspace, preventing accidental creation under the app's fallback directory.
- Kept file enumeration, folder picking, create/rename/delete and import behavior on the existing RuntimeBridge / NativeShellAPI / FileSystemService paths.

Validation: `PYTHONPATH=. python -m pytest -q` — 115 passed, 1 skipped, 57 subtests passed. `node --check js/shell/workspace_files_panel.js` passed.
