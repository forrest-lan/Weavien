# Optional Workspace — initial implementation

- Free writing is the default. No workspace selection required.
- `工作空间` selects an existing folder; it persists as `files.workspaceDirectory` in settings.
- Once selected, opening individual files from other folders does **not** silently switch the workspace.
- `退出` leaves the workspace, without closing any open document or removing any user file.
- File operations remain within the active directory; the free-writing mode retains the old current-directory behavior.
- No new plugin manager, knowledge index, or asset database was introduced.
- This is a minimal folder-based workspace, not AI organization or virtual workspaces.

Test: `python -m pytest -q tests` → 93 passed, 1 skipped, 37 subtests passed. Windows GUI still requires practical verification.
