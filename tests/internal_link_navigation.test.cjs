const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '..');
const get = file => import(pathToFileURL(path.join(root, file)).href);

test('parse safe internal markdown anchor and relative links', async () => {
  const { internalLinkTarget, safeLinkDestination } = await get('js/editor/cm/link_selection_interactions.js');
  assert.deepEqual(internalLinkTarget('#二级标题'), { file:'', anchor:'二级标题' });
  assert.deepEqual(internalLinkTarget('docs/a%20b.md#Overview'), { file:'docs/a b.md', anchor:'Overview' });
  assert.equal(internalLinkTarget('file:///etc/passwd'), null);
  assert.equal(internalLinkTarget('../malware.exe'), null);
  assert.equal(internalLinkTarget('javascript:alert(1)'), null);
  assert.equal(safeLinkDestination('#heading'), null);
  assert.equal(safeLinkDestination('https://example.com'), 'https://example.com/');
});

test('heading positioning uses existing Presentation items and handles duplicate slugs', async () => {
  const { anchorPosition, relativeDocumentPath } = await get('js/shell/internal_links.js');
  const text = '# 介绍\n## 测试标题\n## 测试标题\n';
  const heading = (from, to, start) => ({renderer:'heading', source:{from:start}, data:{contentRange:{from,to}}});
  const editor = {
    getPresentation: () => ({items:[heading(2,4,0),heading(8,12,5),heading(16,20,13)]}),
    getTextRange: (from,to) => text.slice(from,to),
  };
  assert.equal(anchorPosition(editor, '介绍'), 0);
  assert.equal(anchorPosition(editor, '测试标题'), 5);
  assert.equal(anchorPosition(editor, '测试标题-1'), 13);
  assert.equal(anchorPosition(editor, 'missing'), null);
  assert.equal(relativeDocumentPath('D:\\notes\\index.md', 'chapters\\one.md'), 'D:\\notes\\chapters\\one.md');
  assert.equal(relativeDocumentPath('/home/docs/index.md', '../other.md'), '/home/other.md');
});


test('relative document paths preserve Unicode and spaces while rejecting root escape', async () => {
  const { relativeDocumentPath } = await get('js/shell/internal_links.js');
  assert.equal(relativeDocumentPath('D:\\???\\?? A\\??.md', '../?? ??/????.md'), 'D:\\???\\?? ??\\????.md');
  assert.equal(relativeDocumentPath('D:\\??.md', '../??.md'), null);
  assert.equal(relativeDocumentPath('/workspace/current.md', '../../outside.md'), null);
});
