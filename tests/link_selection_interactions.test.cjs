const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '..');
const modulePath = pathToFileURL(path.join(root, 'js/editor/cm/link_selection_interactions.js')).href;
test('modifier-link validation allows only safe navigation schemes', async () => {
  const { safeLinkDestination } = await import(modulePath);
  assert.equal(safeLinkDestination('https://example.com/a', 'https://localhost/'), 'https://example.com/a');
  assert.equal(safeLinkDestination('mailto:hi@example.com', 'https://localhost/'), 'mailto:hi@example.com');
  assert.equal(safeLinkDestination('javascript:alert(1)', 'https://localhost/'), null);
  assert.equal(safeLinkDestination('file:///etc/passwd', 'https://localhost/'), null);
  assert.equal(safeLinkDestination('data:text/html,unsafe', 'https://localhost/'), null);
});
test('editor binds both CM6 extensions without editing bundled CM6', () => {
  const source = fs.readFileSync(path.join(root, 'js/editor/cm/editor_client.js'), 'utf8');
  assert.match(source, /createLinkClickExtension\(/);
  assert.match(source, /createReadableSelectionExtension\(/);
  const extension = fs.readFileSync(path.join(root, 'js/editor/cm/link_selection_interactions.js'), 'utf8');
  assert.match(extension, /event\.ctrlKey \|\| event\.metaKey/);
  assert.match(extension, /ViewPlugin\.fromClass/);
  assert.match(extension, /code-block/);
  assert.match(extension, /blockquote/);
});
