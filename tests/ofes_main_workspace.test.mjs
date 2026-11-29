import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const html = fs.readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const main = fs.readFileSync(new URL('../js/main.js', import.meta.url), 'utf8');
const dialog = fs.readFileSync(new URL('../js/shell/ai_dialog.js', import.meta.url), 'utf8');
const app = fs.readFileSync(new URL('../app.py', import.meta.url), 'utf8');

test('ordinary stable startup retains the editor without loading an OFES view host', () => {
  assert.doesNotMatch(html, /ofes/i);
  assert.match(html, /id="editor-workspace"/);
  assert.match(html, /id="open-ai-assistant"/);
  assert.doesNotMatch(main, /ofes/i);
});

test('lab and workbench remain explicit desktop development entry points', () => {
  assert.match(app, /--ofes-workbench/);
  assert.match(app, /--ofes-lab/);
  assert.match(app, /else server\.app_url/);
});

test('stable AI assistant keeps direct AI and RAG without OFES controls', () => {
  assert.doesNotMatch(dialog, /ofes|collaboration/i);
  assert.match(dialog, /ai_stream_task/);
  assert.match(dialog, /ai-retrieval-select/);
});
