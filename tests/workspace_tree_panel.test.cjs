const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../js/shell/workspace_files_panel.js'),'utf8').replace(/^import .*;\n/,'').replace(/export /g,'');
class Element {
 constructor(){this.children=[];this.dataset={};this.style={};this.events={};this.attributes={};this.classList={toggle(){}};}
 append(...items){for(const item of items)this.children.push(...(item.fragment?item.children:[item]));}
 appendChild(item){this.append(item);}
 replaceChildren(...items){this.children=[];this.append(...items);}
 setAttribute(k,v){this.attributes[k]=v;}
 removeAttribute(k){delete this.attributes[k];}
 addEventListener(k,fn){this.events[k]=fn;}
 querySelectorAll(selector){const all=[];for(const c of this.children){if(c.className?.split(' ').includes(selector.slice(1)))all.push(c);all.push(...c.querySelectorAll(selector));}return all;}
}
const settle=async()=>{for(let i=0;i<25;i++)await new Promise(r=>setImmediate(r));};
function harness(workspaceRoot="/notes"){
 const elements=new Map();for(const id of ['workspace-folder-path','workspace-file-list','workspace-new-file','workspace-new-folder','workspace-add-file','workspace-leave-folder','workspace-choose-folder','file-panel-section-label'])elements.set('#'+id,new Element());
 const calls=[],statuses=[],prompts=[],events={},mutations=[];let menu, allowed=true, finished=0;
 const runtime={available:true,addEventListener:(k,f)=>events[k]=f,async call(method,...args){calls.push([method,...args]);
  if(method==='workspace_tree_snapshot')return {ok:true,workspaceDirectory:workspaceRoot};
  if(method==='settings_get')return null;
  if(method==='settings_set')return {ok:true};
  if(method==='workspace_children')return {ok:true,entries:args[0]==='/notes'?[{name:'Empty',path:'/notes/Empty',kind:'directory'},{name:'Project',path:'/notes/Project',kind:'directory'}]:args[0]==='/notes/Project'?[{name:'draft.md',path:'/notes/Project/draft.md',kind:'file',editable:true}]:[]};
  if(method==='workspace_operation')return {ok:true,path:args[1]+'/'+args[2]};
 }};
 const state={document:{querySelector:s=>elements.get(s)||null,createElement:()=>new Element(),createDocumentFragment:()=>Object.assign(new Element(),{fragment:true})},
  window:{prompt:()=>prompts.shift(),confirm:()=>true},showMenuPopup:(_a,items)=>menu=items,console,Set,Promise};
 vm.createContext(state);vm.runInContext(source,state);
 const panel=state.createWorkspaceFilesPanel({runtime,setStatus:s=>statuses.push(s),openPath:p=>calls.push(['open',p]),beforeMutation:async()=>allowed,afterMutation:async(op,r)=>mutations.push([op,r]),mutationFinished:()=>finished++});
 return {set workspaceRoot(value){workspaceRoot=value;},panel,elements,calls,statuses,prompts,events,mutations,get menu(){return menu;},set allowed(v){allowed=v;},get finished(){return finished;},state};
}
function context(row){row.events.contextmenu({preventDefault(){},stopPropagation(){},clientX:0,clientY:0});}

test('tree expands only selected folders, shows empty directories, and opens nested files',async()=>{
 const h=harness();await h.panel.refresh();const list=h.elements.get('#workspace-file-list');
 assert.equal(list.querySelectorAll('.workspace-folder-item').length,2);
 assert.equal(list.querySelectorAll('.workspace-file-item').length,0);
 assert.equal(h.calls.filter(c=>c[0]==='workspace_children').length,1);
 list.querySelectorAll('.workspace-folder-item')[1].events.click();await settle();
 const file=list.querySelectorAll('.workspace-file-item')[0];assert.equal(file.dataset.path,'/notes/Project/draft.md');
 file.events.click();assert.ok(h.calls.some(c=>c[0]==='open'&&c[1]==='/notes/Project/draft.md'));
 list.querySelectorAll('.workspace-folder-item')[1].events.click();await settle();
 assert.equal(list.querySelectorAll('.workspace-file-item').length,0);
});

test('new child directory uses selected parent, and vetoed mutation releases operation guard',async()=>{
 const h=harness();await h.panel.refresh();const list=h.elements.get('#workspace-file-list');
 context(list.querySelectorAll('.workspace-folder-item')[0]);h.prompts.push('Child');
 h.menu.find(i=>i.label==='新建文件夹…').action();await settle();
 assert.ok(h.calls.some(c=>c[0]==='workspace_operation'&&c[1]==='create_directory'&&c[2]==='/notes/Empty'&&c[3]==='Child'));
 h.allowed=false;h.prompts.push('Blocked');await h.panel.create('directory','/notes');
 assert.ok(!h.calls.some(c=>c.includes('Blocked')));
 h.allowed=true;h.prompts.push('Allowed');await h.panel.create('directory','/notes');
 assert.ok(h.calls.some(c=>c.includes('Allowed')));assert.equal(h.finished,3);
});

test('path boundaries distinguish siblings and remap Windows paths without touching suffix casing',()=>{
 const h=harness();assert.equal(h.state.pathWithin('/notes-old/a','/notes'),false);
 assert.equal(h.state.pathWithin('D:\\Notes\\One.md','d:/notes'),true);
 assert.equal(h.state.remapWorkspacePath('D:\\Notes\\Folder\\Mixed.md','d:/notes/folder','D:\\Notes\\New'),'D:\\Notes\\New/Mixed.md');
});


test('workspace toolbar follows empty, opened and left workspace states',async()=>{
 const h=harness('');
 for(const root of ['', '/notes', '']) {
  h.workspaceRoot=root;await h.panel.refresh();
  assert.equal(h.elements.get('#workspace-leave-folder').hidden,!root);
  for(const id of ['workspace-new-file','workspace-new-folder','workspace-add-file']) assert.equal(h.elements.get('#'+id).disabled,!root);
 }
});
