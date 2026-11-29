const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "..");
const read = file => fs.readFileSync(path.join(root, file), "utf8");

test("Daily is the stable workbench content surface after the sidebar", () => {
  const html = read("index.html");
  const sidebar = html.indexOf('<aside id="sidebar"');
  const daily = html.indexOf('<section id="daily-workbench"');
  const editor = html.indexOf('<section id="editor-workspace"');
  assert.ok(sidebar >= 0 && daily > sidebar && editor > daily);
  assert.doesNotMatch(html, /id="ofes-workspace"/);
});

test("Workbench tabs are independently tracked and closable", () => {
  const main = read("js/main.js");
  assert.match(main, /const openWorkbenchTabs = new Set\(\)/);
  assert.match(main, /function closeWorkbenchTab\(type\)/);
  assert.match(main, /dataset\.workbench = type/);
  assert.match(main, /close\.addEventListener\("click"/);
  assert.match(main, /function activateWorkbenchTab\(type\)/);
});

test("Daily visibility is coordinated without overlaying the sidebar", () => {
  const main = read("js/main.js");
  const dailyCss = read("css/daily_workbench.css");
  assert.match(main, /editorWorkspace\.hidden = Boolean\(activeWorkbenchTab\)/);
  assert.match(main, /onSurfaceChange: visible => setWorkbenchSurface\("daily", visible\)/);
  assert.match(dailyCss, /\.daily-workbench\{position:relative/);
  assert.doesNotMatch(main, /ofes/i);
});

test("Daily workbench reports open/close lifecycle to the shell", () => {
  const daily = read("js/daily/daily_workbench.js");
  assert.match(daily, /onSurfaceChange\(true\)/);
  assert.match(daily, /onSurfaceChange\(false\)/);
});
