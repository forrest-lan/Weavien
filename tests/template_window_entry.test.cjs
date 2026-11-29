const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const main=fs.readFileSync(path.join(__dirname,'../js/main.js'),'utf8');
const source=fs.readFileSync(path.join(__dirname,'../js/shell/ai_dialog.js'),'utf8');
const start=source.indexOf('  async function openTemplates() {');
const end=source.indexOf('  async function rewrite(',start);
async function run(native){
 const calls=[];
 const state={enabled:true,templateManager:{hidden:true},templateForm:{hidden:true},
  open:async()=>calls.push('open'),openTemplateEditor:async seed=>{calls.push(seed.action);return native;},
  renderTemplateManager:()=>calls.push('legacy')};
 vm.createContext(state);vm.runInContext(source.slice(start,end),state);
 await state.openTemplates();return {state,calls};
}
test('AI menu template entry uses the native editor and hides the old overlay',async()=>{
 assert.ok(main.includes('void ai.openTemplates()'));
 const {state,calls}=await run(true);
 assert.deepEqual(calls,['open','manage']);assert.equal(state.templateManager.hidden,true);
});
test('only unavailable native capability uses inline fallback',async()=>{
 const {state,calls}=await run(false);
 assert.deepEqual(calls,['open','manage','legacy']);assert.equal(state.templateManager.hidden,false);
});
