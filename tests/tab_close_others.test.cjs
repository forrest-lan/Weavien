// Run: node --test tests/tab_close_others.test.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../js/main.js'), 'utf8');
function functionSource(signature, nextSignature) {
  const start = source.indexOf(signature);
  const end = source.indexOf(nextSignature, start + signature.length);
  assert.ok(start >= 0 && end > start, `function boundary: ${signature}`);
  return source.slice(start, end);
}
const functions = [
  functionSource('function renderDocumentTabs() {', '\n// External file sync'),
  functionSource('async function closeOtherDocumentTabs(', '\nasync function closeDocumentTab('),
  functionSource('async function closeDocumentTab(', '\nfunction runFormatCommand('),
].join('\n');

function fakeElement() {
  return {
    dataset: {}, events: {}, style: {}, children: [],
    addEventListener(name, handler) { this.events[name] = handler; },
    setAttribute() {},
    append(...children) { this.children.push(...children); },
    appendChild(child) { this.children.push(child); },
    getBoundingClientRect() { return { left: 0, right: 100 }; },
  };
}

test('right-click close others calls bound action and closes all except selected tab', async () => {
  const list = fakeElement();
  list.replaceChildren = () => { list.children = []; };
  list.querySelector = () => null;
  const closed = [];
  let menu;
  const state = {
    document: { createElement: fakeElement }, documentTabList: list,
    workspaceFiles: null, hasUncommittedEdits: false, workspaceMutationBusy: false,
    openDocuments: ['a', 'b', 'c'].map(documentId => ({ documentId, path: documentId + '.md', revision: 1, savedRevision: 1 })),
    activeDocumentId: 'a',
    tabActions: { activate: null, close: null, closeOthers: null },
    documentDisplayName: item => item.documentId,
    basename: value => value,
    setStatus: () => {},
    showMenuPopup: (_tab, items) => { menu = items[0]; },
    window: { dispatchEvent() {}, CustomEvent: function () {}, confirm: () => true },
    CustomEvent: function () {},
    syncFileState: () => {},
    refreshDocumentTabs: async () => {},
    currentSnapshot: null,
  };
  const context = vm.createContext(state);
  vm.runInContext(functions, context);
  const protocol = {
    async closeDocument(documentId) {
      closed.push(documentId);
      state.openDocuments = state.openDocuments.filter(item => item.documentId !== documentId);
      return { ok: true, snapshot: { documentId: 'b' } };
    },
  };
  const editor = { flush: async () => {}, loadSnapshot: async () => {} };
  state.tabActions.closeOthers = id => vm.runInContext('closeOtherDocumentTabs', context)(editor, protocol, {}, id);
  vm.runInContext('renderDocumentTabs()', context);
  assert.equal(list.children.length, 3);
  list.children[1].events.contextmenu({ preventDefault() {}, stopPropagation() {}, clientX: 10, clientY: 10 });
  assert.equal(menu.disabled, false);
  menu.action();
  for (let i = 0; i < 30 && closed.length < 2; i++) await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(closed, ['a', 'c']);
  assert.deepEqual(state.openDocuments.map(item => item.documentId), ['b']);
});
