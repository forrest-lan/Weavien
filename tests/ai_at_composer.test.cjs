const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const ai = fs.readFileSync(path.join(root, 'js/shell/ai_dialog.js'), 'utf8');
const css = fs.readFileSync(path.join(root, 'css/ai.css'), 'utf8');

test('@ menu preserves existing prompt/template execution path', () => {
  for (const needle of ['ai-at-menu', 'function atChoices(', 'function applyAtItem(', 'function consumeAtTokens()', 'ai_template_list', 'kind: "template"', 'kind: "prompt"'])
    assert.ok(ai.includes(needle), needle);
});
test('@ context routes to existing scope/retrieval selectors rather than a new knowledge service', () => {
  for (const needle of ['"当前文档"', '"当前选区"', '"知识库"', '"笔记"', '"全部资料"', 'scopeSelect.value = item.value', 'retrievalSelect.value = item.value', 'ai_stream_task'])
    assert.ok(ai.includes(needle), needle);
});
test('keyboard navigation and natural language fallback coexist', () => {
  assert.match(ai, /event\.key === "ArrowDown"/);
  assert.match(ai, /event\.key === "ArrowUp"/);
  assert.match(ai, /event\.key === "Escape"/);
  assert.match(ai, /event\.key === "Enter"/);
  assert.match(ai, /if \(!template && !instruction\) return;/);
});
test('advanced controls and result operations are visually collapsed by default', () => {
  assert.match(ai, /class="ai-targetbar" id="ai-advanced-options" hidden/);
  assert.match(ai, /<details class="ai-result-actions" hidden>/);
  assert.match(css, /\.ai-at-menu\[hidden\]/);
  assert.match(css, /\.ai-compose \.ai-targetbar\[hidden\]/);
  assert.match(ai, /aria-controls="ai-advanced-options" aria-expanded="false"/);
  assert.doesNotMatch(ai, /data-action="at-menu"|ai-task-select|renderTaskSelect/);
});

test('typing @ exposes sources first and @模板 opens the existing template catalog on demand', () => {
  const start = ai.indexOf('  function atChoices(');
  const end = ai.indexOf('  function renderChips()', start);
  const atBasics = [{name: '当前文档', kind: 'document-reference'}, {name: '知识库', kind: 'retrieval'}];
  const templateCache = Array.from({length: 20}, (_, i) => ({id: `t${i}`, name: `写作模板 ${i}`}));
  const context = vm.createContext({atBasics, templateCache});
  vm.runInContext(ai.slice(start, end), context);
  const choices = context.atChoices;
  assert.equal(choices().filter(item => item.kind === 'template').length, 0);
  assert.equal(choices().at(-1).kind, 'template-picker');
  assert.equal(choices('模板').filter(item => item.kind === 'template').length, 20);
  assert.equal(choices('模板').some(item => item.kind === 'manage'), true);
  assert.equal(choices('模板19')[0].value, 't19');
  assert.equal(choices('知识')[0].kind, 'retrieval');
});
test('source editing remains through existing verified editor applyChanges', () => {
  assert.match(ai, /editor\.applyChanges\(/);
  assert.match(ai, /validateApplication\("replace"\)/);
});

test('typed @ references combine in order and leave unknown mentions in the instruction', async () => {
  const {parseAIContextTokens} = await import('../js/shell/ai_dialog.js');
  const tokens = new Map([
    ['当前文档', {kind: 'document-reference', referenceLabel: '当前文档'}],
    ['知识库', {kind: 'knowledge', referenceLabel: '知识库'}],
    ['笔记', {kind: 'notes', referenceLabel: '笔记'}],
    ['模板(简洁)', {kind: 'template'}],
  ]);
  const result = parseAIContextTokens('结合 @当前文档 和 @知识库，参考 @笔记、@模板(简洁)。保留 @笔记胶囊 与 user@笔记', tokens);
  assert.deepEqual(result.items.map(item => item.kind), ['document-reference', 'knowledge', 'notes', 'template']);
  assert.equal(result.instruction, '结合 当前文档 和 知识库，参考 笔记、。保留 @笔记胶囊 与 user@笔记');
  assert.equal(parseAIContextTokens('@当前文档 @知识库', tokens).instruction, '');
});

test('cursor-only proposals permit insertion and reject replacement or stale anchors', async () => {
  const {WeavienEditorClient} = await import('../js/editor/cm/editor_client.js');
  const p = WeavienEditorClient.prototype;
  const state = {documentId: 'doc', revision: 3, sourceStable: true, offsetSpace: 'utf16'};
  const editor = {getDocumentState: () => state, isValidSourceRange: () => true};
  const range = {from: 2, to: 2};
  const proposal = {...state, resultComplete: true, scope: 'selection', targetType: 'insertion', range, insertRange: range};
  assert.deepEqual(p.validateProposal.call(editor, proposal, {mode: 'insert'}), {ok: true, range});
  assert.equal(p.validateProposal.call(editor, proposal).reason, 'invalid_insertion_anchor');
  assert.equal(p.validateProposal.call(editor, {...proposal, insertRange: {from: 3, to: 3}}, {mode: 'insert'}).reason, 'invalid_insertion_anchor');
  assert.equal(p.validateProposal.call(editor, {...proposal, revision: 2}, {mode: 'insert'}).reason, 'revision_mismatch');
});

test('the obsolete inline overlay and shortcut are absent from live editor code', () => {
  const editor = fs.readFileSync(path.join(root, 'js/editor/cm/editor_client.js'), 'utf8');
  const reading = fs.readFileSync(path.join(root, 'css/reading_themes.css'), 'utf8');
  assert.doesNotMatch(editor, /openInlineAI|positionInlineAI|inline_ai_stream|Alt-a/);
  assert.doesNotMatch(reading, /weavien-inline-ai/);
});
