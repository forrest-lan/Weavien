import test from 'node:test';
import assert from 'node:assert/strict';
import { mountOFESWorkbench } from '../js/ofes/dynamic_ui_renderer.js';

class Node {
 constructor(tag,doc){this.tagName=tag;this.ownerDocument=doc;this.children=[];this.dataset={};this.listeners={};this.value='';this.className='';this.textContent='';}
 append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
 addEventListener(name,fn){this.listeners[name]=fn;}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this);this.removed=true;}
 querySelector(selector){const id=selector.match(/data-output-id="([^"]+)"/);const walk=n=>{if(id&&n.dataset.outputId===id[1])return n.children.find(x=>x.className==='ofes-output-value');for(const c of n.children){const r=walk(c);if(r)return r;}return null;};return walk(this);}
}
const doc={createElement(tag){return new Node(tag,doc);}};
const unit={kind:'element',element_id:'unit.knowledge',operation_id:'knowledge.search',title:'Knowledge',active:true,inputs:[{id:'topic',label:'Topic',type:'text',required:true}],outputs:[{id:'sources',label:'Sources',type:'source-list'}]};
const presentation={kind:'ofes-workbench',units:[unit],relations:[],execution:null,error:null};

test('workbench disables execution until required input and delegates action to Python',async()=>{
 const container=new Node('main',doc);let call;
 const mounted=mountOFESWorkbench(container,presentation,{dispatch:async(action,payload)=>{call={action,payload};return {...presentation,units:[{...unit,status:{lifecycle:'active',availability:{available:true,state:'ready'}}}],execution:{outputs:{'unit.knowledge':{sources:[]}}},progress:[{element_id:'unit.knowledge',status:'completed'}],transfers:[{relation_id:'r1'}],data_sources:[{path:'note.md'}]};}});
 const find=(node,predicate)=>{if(predicate(node))return node;for(const child of node.children||[]){const result=find(child,predicate);if(result)return result;}return null;};
 let form=find(mounted.element,x=>x.className?.startsWith('ofes-element'))?.children.find(x=>x.tagName==='form');
 const input=form.children[0].children[1],submit=form.children.at(-1);assert.equal(submit.disabled,true);
 input.value='OFES';input.listeners.input();assert.equal(submit.disabled,false);
 await form.listeners.submit({preventDefault(){}});
 assert.deepEqual(call,{action:'execute',payload:{topic:'OFES'}});
 const classes=[];const walk=node=>{classes.push(node.className);for(const child of node.children)walk(child);};walk(mounted.element);
 assert.ok(classes.includes('ofes-status is-ready'));assert.ok(classes.some(x=>x.split(' ').includes('ofes-progress')));
 assert.ok(classes.some(x=>x.split(' ').includes('ofes-transfers')));assert.ok(classes.some(x=>x.split(' ').includes('ofes-sources')));
 mounted.destroy();assert.equal(mounted.element.removed,true);
});

test('main workbench renders explicit relation authorization and lifecycle actions',async()=>{
 const proposed={...presentation,relations:[{id:'rel-1',source:'unit.knowledge',source_operation:'knowledge.search',target:'unit.analysis',target_operation:'analysis.run',purpose:'capability-match',state:'proposed'}]};
 const container=new Node('main',doc);let call;
 const mounted=mountOFESWorkbench(container,proposed,{dispatch:async(action,payload)=>{call={action,payload};return {...proposed,relations:[{...proposed.relations[0],state:'active',authorized:true}]};}});
 const find=(node,predicate)=>{if(predicate(node))return node;for(const child of node.children||[]){const result=find(child,predicate);if(result)return result;}return null;};
 const authorize=find(mounted.element,node=>node.tagName==='button'&&node.textContent==='授权并连接');
 assert.ok(authorize);await authorize.listeners.click();
 assert.deepEqual(call,{action:'authorize_relation',payload:{relation_id:'rel-1'}});
 mounted.destroy();
});

test('workbench exposes workspace selection and does not claim ready without knowledge scope',async()=>{
 const scoped={...presentation,can_execute:false,knowledge_scope:{available:false,code:'knowledge_scope_unavailable',message:'请选择一个工作空间'}};
 const container=new Node('main',doc);let call;
 const mounted=mountOFESWorkbench(container,scoped,{dispatch:async(action,payload)=>{call={action,payload};return {...scoped,knowledge_scope:{available:true,path:'/workspace',sourceCount:2},can_execute:true};}});
 const find=(node,predicate)=>{if(predicate(node))return node;for(const child of node.children||[]){const result=find(child,predicate);if(result)return result;}return null;};
 const summary=find(mounted.element,node=>node.className==='ofes-workspace-summary');
 assert.equal(summary.textContent,'需要先选择可读取的 Workspace。');
 const picker=find(mounted.element,node=>node.tagName==='button'&&node.textContent==='选择工作空间');
 assert.ok(picker);await picker.listeners.click();
 assert.deepEqual(call,{action:'select_workspace',payload:{}});
 assert.equal(mounted.presentation.can_execute,true);
 mounted.destroy();
});
