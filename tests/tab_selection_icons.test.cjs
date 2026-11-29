const {test}=require('node:test'), assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.resolve(__dirname,'..');
const main=fs.readFileSync(path.join(root,'js/main.js'),'utf8');
const icons=fs.readFileSync(path.join(root,'js/shell/ui_icons.js'),'utf8').replace(/export /g,'');
const render=main.slice(main.indexOf('function renderDocumentTabs()'),main.indexOf('// External file sync'));
class Node {
 constructor(){this.children=[];this.dataset={};this.attributes={};}
 setAttribute(k,v){this.attributes[k]=v;}
 addEventListener(){} replaceChildren(){this.children=[];} append(...nodes){this.children.push(...nodes);} appendChild(node){this.children.push(node);}
 querySelector(){return this.children.find(x=>x.className.split(' ').includes('active'));}
 getBoundingClientRect(){return {left:0,right:100};}
}
for(const activeWorkbenchTab of [null,'daily']) {
 test('exactly one current page when workbench is '+String(activeWorkbenchTab),()=>{
  const list=new Node();
  const state={document:{createElement:()=>new Node()},documentTabList:list,workspaceFiles:null,openDocuments:[{documentId:'a',revision:1,savedRevision:1}],activeDocumentId:'a',hasUncommittedEdits:true,activeWorkbenchTab,openWorkbenchTabs:new Set(['daily']),documentDisplayName:()=> '未命名.md',tabActions:{},closeWorkbenchTab(){},activateWorkbenchTab(){}};
  vm.createContext(state);vm.runInContext(icons+'\n'+render+';renderDocumentTabs()',state);
  const selected=list.children.filter(x=>x.attributes['aria-selected']==='true');
  assert.equal(selected.length,1);
  assert.equal(selected[0].dataset.workbench,activeWorkbenchTab==='daily'?'daily':undefined);
  assert.equal(list.children[0].dataset.dirty,'true');
 });
}
test('UI icons share one Material Symbols grid and reject unknown names',()=>{
 const state={};vm.createContext(state);vm.runInContext(icons,state);
 for(const name of ['close','plus','settings','sidebar','folder','calendar','file']){
  const svg=state.iconMarkup(name);assert.match(svg,/viewBox="0 -960 960 960"/);assert.match(svg,/fill="currentColor"/);assert.match(svg,/aria-hidden="true"/);
 }
 assert.throws(()=>state.iconMarkup('<script>'));
});


test('icon rendering retains safe visible workspace label across repeated installs',()=>{
 const node={dataset:{uiIcon:'folder',uiLabel:'选择工作空间'},children:[],ownerDocument:{createElement:()=>({})},set innerHTML(value){this.markup=value;this.children=[]},append(label){this.children.push(label)}};
 const state={};vm.createContext(state);vm.runInContext(icons,state);
 const root={querySelectorAll:()=>[node]};
 state.installUIIcons(root);state.installUIIcons(root);
 assert.equal(node.children.length,1);assert.equal(node.children[0].textContent,'选择工作空间');
 assert.match(node.markup,/viewBox="0 -960 960 960"/);
});
