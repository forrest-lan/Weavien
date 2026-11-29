const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '..', 'js/shell/ai_dialog.js'), 'utf8');
test('@笔记 selects existing read-only retrieval; Agent entry remains available', () => {
  assert.match(code, /name: "笔记", kind: "retrieval", value: "notes"/);
  assert.match(code, /async function submitAgentQuestion\(\)/);
  assert.match(code, /startTask\(\{ kind: "agent", prompt: instruction \}/);
});
