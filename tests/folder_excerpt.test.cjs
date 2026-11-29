const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const src=fs.readFileSync(path.join(__dirname,'../js/shell/folder_search.js'),'utf8')
  .replace(/^import .*;\n/,'').replaceAll('export function ','function ').replaceAll('export async function ','async function ');
const context={};vm.createContext(context);
vm.runInContext(src+'\nthis.excerpt=formatSourceExcerpt;',context);
test('source excerpt includes relative path and line',()=>{
  assert.equal(context.excerpt({snippet:'你好',relativePath:'资料/笔记.md',line:8}),'> 你好\n\n来源：资料/笔记.md:8');
});
test('source excerpt quotes multiple lines and bounds length',()=>{
  assert.equal(context.excerpt({snippet:'a\nb',path:'a.md',line:1}),'> a\n> b\n\n来源：a.md:1');
  assert.match(context.excerpt({snippet:'abcdef',path:'a.md'},{maxLength:3}),/^> abc…/);
});
test('source excerpt strips newlines in path',()=>{
  assert.equal(context.excerpt({snippet:'x',relativePath:'a\nspoof',line:0}),'> x\n\n来源：a spoof');
});
