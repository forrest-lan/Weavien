import test from 'node:test';
import assert from 'node:assert/strict';
import { createOFESWorkspace } from '../js/ofes/ofes_workspace.js';

class Node {
  constructor(tag, doc) {
    this.tagName = tag; this.ownerDocument = doc; this.children = []; this.dataset = {};
    this.listeners = {}; this.value = ''; this.className = ''; this.textContent = '';
    this.hidden = false; this.type = '';
    const classes = new Set();
    this.classList = {
      add: name => classes.add(name),
      remove: name => classes.delete(name),
      contains: name => classes.has(name),
      toggle: (name, force) => { (force ?? !classes.has(name)) ? classes.add(name) : classes.delete(name); },
      _set: classes,
    };
  }
  append(...nodes) { for (const node of nodes) { node.parent = this; this.children.push(node); } }
  appendChild(node) { this.append(node); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  addEventListener(name, handler) { (this.listeners[name] ||= []).push(handler); }
  querySelector(selector) { return this[selector] || null; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(x => x !== this); this.removed = true; }
}

const makeDocument = () => {
  const doc = {
    body: null, listeners: {},
    createElement(tag) { return new Node(tag, doc); },
    addEventListener(name, handler) { (doc.listeners[name] ||= []).push(handler); },
    removeEventListener(name, handler) {
      doc.listeners[name] = (doc.listeners[name] || []).filter(item => item !== handler);
    },
    querySelector() { return null; },
  };
  doc.body = new Node('body', doc);
  return doc;
};

function build({ available = true, presentation = { kind: 'ofes-workbench', units: [], relations: [] } } = {}) {
  const doc = makeDocument();
  globalThis.document = doc;
  const status = new Node('span', doc);
  const root = new Node('section', doc);
  root.hidden = true;
  root.querySelector = selector => selector === '#ofes-workspace-status' ? status : null;
  const launch = new Node('button', doc);
  const close = new Node('button', doc);
  const content = new Node('div', doc);
  // The editor is a separate, pre-existing DOM subtree owned by CM6.
  const editor = new Node('main', doc);
  const documentBody = new Node('div', doc);
  documentBody.textContent = 'unsaved editor text';
  editor.children = [documentBody];
  const calls = [];
  const runtime = {
    available,
    async call(method, action, payload) {
      calls.push([method, action, payload]);
      return { ok: true, presentation, actions: [] };
    },
  };
  return { doc, root, launch, close, content, editor, documentBody, status, runtime, calls,
           handle: createOFESWorkspace({ root, launchButton: launch, closeButton: close, content, runtime,
                                        onStatus: () => {} }) };
}

const click = node => node.listeners.click?.forEach(handler => handler({ preventDefault() {} }));
const keydown = (doc, key) => (doc.listeners.keydown || []).forEach(handler => handler({ key }));

test('opening OFES only reveals the in-window view host and never touches the editor', async () => {
  const ui = build();
  assert.equal(globalThis.window, undefined, 'no browser window API may be needed');
  const editorSnapshot = ui.editor.children.slice();
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(ui.root.hidden, false);
  assert.equal(ui.doc.body.classList.contains('ofes-workspace-open'), true);
  assert.equal(ui.editor.children.length, 1);
  assert.equal(ui.editor.children[0], editorSnapshot[0]);
  assert.equal(ui.documentBody.textContent, 'unsaved editor text');
  assert.deepEqual(ui.calls[0], ['ofes_presentation', undefined, undefined]);
  assert.ok(ui.content.children.length >= 1, 'view host rendered inside the same document');
});

test('closing by button or Escape restores the editor without rebuilding it', async () => {
  const ui = build();
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  click(ui.close);
  assert.equal(ui.root.hidden, true);
  assert.equal(ui.doc.body.classList.contains('ofes-workspace-open'), false);
  assert.equal(ui.editor.children[0], ui.documentBody);

  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(ui.root.hidden, false);
  keydown(ui.doc, 'Escape');
  assert.equal(ui.root.hidden, true);
  keydown(ui.doc, 'a');
  assert.equal(ui.root.hidden, true, 'unrelated keys must not open or close the view');
  assert.equal(ui.editor.children.length, 1);
});

test('reopening refreshes Python presentation without recreating editor or tabs', async () => {
  const ui = build();
  const callsBefore = ui.calls.length;
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(ui.calls.length, callsBefore + 2);
  assert.equal(ui.editor.children[0], ui.documentBody);
  assert.equal(ui.handle.opened, true);
  ui.handle.destroy();
  assert.equal(ui.root.hidden, true);
  assert.equal(ui.handle.opened, false);
});

test('clicking a document tab dismisses the overlay but never the editor', async () => {
  const ui = build();
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(ui.root.hidden, false);
  const closest = selector => selector.includes('.document-tab') ? { className: 'document-tab' } : null;
  (ui.doc.listeners.click || []).forEach(handler => handler({ target: { closest } }));
  assert.equal(ui.root.hidden, true);
  assert.equal(ui.doc.body.classList.contains('ofes-workspace-open'), false);
  assert.equal(ui.editor.children[0], ui.documentBody);
  assert.equal(ui.documentBody.textContent, 'unsaved editor text');
  // A click that is not a document-navigation target keeps the surface open.
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  (ui.doc.listeners.click || []).forEach(handler => handler({ target: { closest: () => null } }));
  assert.equal(ui.root.hidden, false);
});

test('destroy removes the document click listener', async () => {
  const ui = build();
  const before = (ui.doc.listeners.click || []).length;
  assert.equal(before, 1);
  ui.handle.destroy();
  assert.equal((ui.doc.listeners.click || []).length, 0);
});

test('unavailable runtime reports status without showing or creating a surface', async () => {
  const ui = build({ available: false });
  click(ui.launch);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(ui.root.hidden, false);
  assert.equal(ui.status.textContent, 'Python Runtime 不可用');
  assert.equal(ui.calls.length, 0);
  assert.equal(ui.editor.children[0], ui.documentBody);
});