const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const read = (name) => fs.readFileSync(path.join(__dirname, "..", name), "utf8");

test("Daily surface is a content-column tab and does not overlay the sidebar or AI dock", () => {
  const daily = read("css/daily_workbench.css");
  const ai = read("css/ai.css");
  const shell = read("css/shell.css");
  const resizer = read("js/shell/pane_resizer.js");

  assert.match(daily, /\.daily-workbench\{position:relative;z-index:1;flex:1 1 0/);
  assert.match(ai, /#ai-panel\s*\{[^}]*position:\s*relative;[^}]*z-index:\s*130;/s);
  assert.match(shell, /\.pane-resizer-ai\s*\{\s*position:\s*relative;\s*z-index:\s*131;/);
  assert.match(resizer, /target\.id === "ai-panel"[\s\S]*pane-resizer-ai/);
});

test("switching back to a document tab dismisses Daily without destroying editor state", () => {
  const main = read("js/main.js");
  const activate = main.slice(main.indexOf("async function activateDocumentTab"), main.indexOf("async function closeOtherDocumentTabs"));
  // Stable Workbench routes document navigation through one helper that
  // dismisses Daily without disturbing the mounted editor.
  assert.match(activate, /await editor\.loadSnapshot\(response\.snapshot\);[\s\S]*dismissWorkbenchSurfaces\(\);/);
  assert.match(activate, /if \(documentId === activeDocumentId\) \{\s*dismissWorkbenchSurfaces\(\);\s*editor\.focus\?\.\(\);\s*return true;/);
  assert.match(main, /function dismissWorkbenchSurfaces\(\) \{\s*dismissDailyWorkbench\(\);\s*\}/);
  const dailyCss = read("css/daily_workbench.css");
  assert.match(dailyCss, /\.daily-workbench\[hidden\]\{display:none!important\}/);
});
