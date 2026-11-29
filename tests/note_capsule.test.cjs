const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../js/daily/note_capsule.js'), 'utf8').replace('export function', 'function');

function fixture() {
  const els = {};
  const create = id => els[id] = {
    hidden: id === 'note-capsule-overlay', value: '', disabled: false, textContent: '',
    listeners: {}, addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    fire(type, e = {}) { return Promise.all((this.listeners[type] || []).map(fn => fn(e))); },
    focus() { this.focused = true; },
  };
  for (const id of ['note-capsule-overlay', 'note-capsule-input', 'note-capsule-save',
    'note-capsule-status', 'daily-quick-capture', 'note-capsule-close']) create(id);
  const document = { getElementById: id => els[id], activeElement: { focus() {} } };
  const window = { listeners: {}, addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); } };
  const sandbox = { document, window, console };
  vm.createContext(sandbox);
  vm.runInContext(source + '\nthis.setup = setupNoteCapsule;', sandbox);
  return { els, window, setup: sandbox.setup, document };
}
const settle = () => new Promise(resolve => setTimeout(resolve, 0));
test('open by homepage and keyboard; successful append clears input only after save', async () => {
  const f = fixture(), calls = [];
  f.setup({ document: f.document, runtime: { call: async (...args) => { calls.push(args); return {ok:true}; } } });
  await f.els['daily-quick-capture'].fire('click');
  assert.equal(f.els['note-capsule-overlay'].hidden, false);
  f.els['note-capsule-input'].value = '灵感';
  await f.els['note-capsule-save'].fire('click'); await settle();
  assert.equal(calls[0][0], 'append_note_capsule');
  assert.equal(calls[0][1], '灵感');
  assert.equal(f.els['note-capsule-input'].value, '');
  assert.equal(f.els['note-capsule-overlay'].hidden, true);
  const ev = {ctrlKey:true,shiftKey:true,altKey:false,key:'N',preventDefault(){},stopPropagation(){}};
  f.window.listeners.keydown[0](ev);
  assert.equal(f.els['note-capsule-overlay'].hidden, false);
});
test('failed save preserves typed content, cancellation does not write elsewhere', async () => {
  const f = fixture(), calls=[];
  f.setup({document:f.document,runtime:{call:async (...args)=>{calls.push(args[0]);return args[0]==='append_note_capsule'?{needsWorkspace:true}:{ok:true,cancelled:true};}}});
  await f.els['daily-quick-capture'].fire('click');
  f.els['note-capsule-input'].value='留下来';
  await f.els['note-capsule-save'].fire('click'); await settle();
  assert.equal(f.els['note-capsule-input'].value,'留下来');
  assert.equal(f.els['note-capsule-overlay'].hidden,false);
  assert.deepEqual(calls,['append_note_capsule','choose_working_directory']);
});
