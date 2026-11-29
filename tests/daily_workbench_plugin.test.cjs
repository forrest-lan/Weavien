const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../js/plugins/daily_workbench_plugin.js'), 'utf8')
  .replace(/^import .*\r?\n/, '')
  .replace(/export const /g, 'const ')
  .replace('export function ', 'function ');
const context = { Object, Boolean };
vm.createContext(context);
vm.runInContext(`${source}\nthis.createDailyWorkbenchPlugin=createDailyWorkbenchPlugin;`, context);

const contribution = () => ({
  id: 'daily.workbench',
  owner: 'weavien.daily-workbench',
  descriptor: { surface: 'workbench', module: 'daily.workbench', title: '每日工作启动台' },
});

test('adapter creates once, disposes on contribution removal and recreates on enable', () => {
  const root = { hidden: true };
  const launchButton = { hidden: true };
  const instances = [];
  const setup = options => {
    const instance = { options, disposed: 0, dismissed: 0,
      dispose() { this.disposed += 1; },
      dismiss() { this.dismissed += 1; },
      open() {},
    };
    instances.push(instance);
    return instance;
  };
  const plugin = context.createDailyWorkbenchPlugin({ root, launchButton, setup, marker: 7 });

  assert.equal(plugin.sync([contribution()]), true);
  assert.equal(plugin.sync([contribution()]), true);
  assert.equal(instances.length, 1);
  assert.equal(instances[0].options.marker, 7);
  assert.equal(launchButton.hidden, false);
  assert.equal(plugin.isActive(), true);

  plugin.dismiss();
  assert.equal(instances[0].dismissed, 1);
  assert.equal(plugin.sync([]), false);
  assert.equal(instances[0].disposed, 1);
  assert.equal(root.hidden, true);
  assert.equal(launchButton.hidden, true);
  assert.equal(plugin.isActive(), false);

  assert.equal(plugin.sync([contribution()]), true);
  assert.equal(instances.length, 2);
});

test('adapter rejects spoofed descriptors and final dispose is idempotent', () => {
  const root = { hidden: false };
  const launchButton = { hidden: false };
  let setups = 0;
  const plugin = context.createDailyWorkbenchPlugin({ root, launchButton,
    setup: () => ({ dispose() {}, open() {} }) });

  assert.equal(plugin.sync([{ ...contribution(), owner: 'other.plugin' }]), false);
  assert.equal(plugin.sync([{ ...contribution(), descriptor: { surface: 'sidebar', module: 'daily.workbench' } }]), false);
  assert.equal(setups, 0);

  assert.equal(plugin.sync([contribution()]), true);
  plugin.dispose();
  plugin.dispose();
  assert.equal(plugin.isDisposed(), true);
  assert.equal(plugin.isActive(), false);
  assert.equal(root.hidden, true);
  assert.equal(launchButton.hidden, true);
  assert.equal(plugin.sync([contribution()]), false);
});
