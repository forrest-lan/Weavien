const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../js/shell/window_chrome.js'), 'utf8')
  .replace('export async function', 'async function');

async function setup(enabled) {
  const calls = [];
  const node = () => ({
    hidden: true, events: {}, classList: { add() {}, toggle() {} },
    addEventListener(name, handler) { this.events[name] = handler; },
    setAttribute() {}, appendChild() {},
  });
  const header = node(), controls = node(), window = node();
  controls.querySelector = node;
  window.confirm = () => false;
  window.chrome = { webview: { postMessage: message => calls.push(message[2]) } };
  const context = vm.createContext({
    document: { createElement: node, getElementById: id => id === 'app-header' ? header : controls },
    window, console, clearTimeout, setTimeout,
  });
  vm.runInContext(source, context);
  await context.installWindowChrome({
    runtime: { stop() {}, startPolling() {}, async drain() {}, available: true, async call(_, action) { calls.push(action); return { ok: enabled }; } },
    hasUnsavedChanges: () => true,
    setStatus() {},
  });
  return { header, controls, window, calls };
}

test('native controls stay hidden when Windows chrome is unavailable', async () => {
  const { controls, calls } = await setup(false);
  assert.equal(controls.hidden, true);
  assert.deepEqual(calls, ['enable']);
});

test('blank title bar handles drag and maximize while controls keep their own clicks', async () => {
  const { header, controls, window, calls } = await setup(true);
  const event = { button: 0, clientX: 10, clientY: 10, target: { closest: () => null } };
  header.events.pointerdown(event);
  window.events.pointermove({ ...event, buttons: 1, clientX: 18 });
  header.events.dblclick(event);
  header.events.dblclick({ ...event, target: { closest: () => true } });
  controls.events.click({ target: { closest: () => ({ dataset: { windowAction: 'close' } }) } });
  assert.equal(controls.hidden, false);
  assert.deepEqual(calls, ['enable', 'drag', 'toggle-maximize']);
});

test('confirmed close sends a one-way message instead of a bridge call', async () => {
  const { controls, window, calls } = await setup(true);
  window.confirm = () => true;
  controls.events.click({ target: { closest: () => ({ dataset: { windowAction: 'close' } }) } });
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(calls, ['enable', 'weavien-native-close']);
});
