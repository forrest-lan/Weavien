# Weavien 2.3.2 — OFES Observer Entry Restoration

The uploaded Codex 2.3.2 build had removed the OFES entry entirely. This
follow-up restores a compact OFES observer icon in the native title bar.

Behavior:
- Opens `demos/ofes-gui-lab/workbench.html` in a separate named popup window.
- Does not create a document tab or replace the CM6 editor workspace.
- Keeps the observer optional; it opens only after an explicit user click.
- Existing AI Assistant OFES collaboration mode is unchanged.
- The title bar action area was widened to fit the additional entry.

Validation:
- JavaScript syntax: `node --check js/main.js` passed.
- Focused regression: 16 passed.
- Windows pywebview popup behavior still requires manual desktop acceptance.
