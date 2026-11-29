const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../js/shell/template_editor_window.js'),'utf8').replace(/^import .*;\n/gm,'');
class Element{constructor(){this.events={};this.children=[];this.style={};this.hidden=false;this.value='';this.checked=false;}addEventListener(k,f){this.events[k]=f;}setAttribute(){}append(...c){this.children.push(...c);}appendChild(c){this.append(c);}replaceChildren(){this.children=[];}focus(){}reportValidity(){return true;}}
async function setup(){
 const nodes={};for(const key of ['.ai-template-manager','form','.ai-template-list','[data-template-action="delete"]','[data-template-action="new"]','[data-template-action="close"]','[data-template-action="cancel"]'])nodes[key]=new Element();
 const form=nodes.form;form.hidden=true;form.elements={};for(const key of ['template_id','name','description','prompt','scope','result_mode','without_selection','use_nearby'])form.elements[key]=new Element();
 const root=new Element();root.querySelector=s=>nodes[s];const saved=[];let confirm=false;
 const state={TEMPLATE_EDITOR_MARKUP:'',document:{querySelector:()=>root,createElement:()=>new Element(),addEventListener(){}},window:{confirm:()=>confirm,pywebview:{api:{template_list:async()=>[],initial_state:async()=>({action:'new'}),template_save:async data=>{saved.push(data);return {ok:true,template:{...data,id:'new'}};},close_window:async()=>({ok:true})}}},console};
 vm.createContext(state);vm.runInContext(source,state);for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));
 return {state,nodes,form,saved,set confirm(v){confirm=v}};
}
test('native form preserves an unsaved draft when switching or closing is declined',async()=>{
 const h=await setup();assert.equal(h.form.hidden,false);h.form.elements.prompt.value='draft';
 assert.equal(h.state.window.templateEditorCanClose(),false);
 assert.equal(h.state.window.templateEditorOpen({action:'manage'}),false);assert.equal(h.form.elements.prompt.value,'draft');
 h.confirm=true;assert.equal(h.state.window.templateEditorOpen({action:'manage'}),true);assert.equal(h.form.hidden,true);
});
test('native form saves through existing template API and becomes clean',async()=>{
 const h=await setup();h.form.elements.name.value='Tasks';h.form.elements.prompt.value='Extract {{document}}';h.form.elements.scope.value='document';
 await h.form.events.submit({preventDefault(){}});
 assert.equal(h.saved.length,1);assert.equal(h.saved[0].prompt,'Extract {{document}}');assert.equal(h.form.elements.template_id.value,'new');
 assert.equal(h.state.window.templateEditorCanClose(),true);assert.equal(h.nodes['.ai-template-manager'].inert,false);
});
