import test from 'node:test';
import assert from 'node:assert/strict';
import { mountElement, mountWorkspace } from '../js/ofes/dynamic_ui_renderer.js';
class Node {
  constructor(tag, doc){this.tagName=tag;this.ownerDocument=doc;this.children=[];this.dataset={};this.listeners={};this.value='';this.checked=false;this.textContent='';this.className='';}
  append(...nodes){this.children.push(...nodes);}
  addEventListener(name,fn){this.listeners[name]=fn;}
  remove(){this.removed=true;}
  querySelector(selector){const id=selector.match(/data-output-id="([^"]+)"/);const walk=n=>{if(id&&n.dataset.outputId===id[1])return n.children.find(x=>x.className==='ofes-output-value');for(const c of n.children){const r=walk(c);if(r)return r;}return null;};return walk(this);}
}
const doc={createElement(tag){return new Node(tag,doc);}};
const container=new Node('main',doc);
const spec={kind:'element',element_id:'demo.search',operation_id:'search.run',title:'Search',inputs:[{id:'query',label:'Query',type:'text',required:true}],outputs:[{id:'results',label:'Results',type:'source-list'}]};
test('mounts safe controls, invokes contract operation and renders output as text',async()=>{
 let call;const mounted=mountElement(container,spec,{invoke:async(op,payload)=>{call={op,payload};return{results:[{title:'<script>not html</script>'}]};}});
 const form=mounted.element.children.find(x=>x.tagName==='form');const field=mounted.controls.get('query').control;field.value='research';let prevented=false;
 await form.listeners.submit({preventDefault(){prevented=true;}});
 assert.equal(prevented,true);assert.deepEqual(call,{op:'search.run',payload:{query:'research'}});
 const output=mounted.element.children.find(x=>x.className==='ofes-outputs').children[0].children[1];
 assert.match(output.textContent,/not html/);assert.equal(output.children.length,0);
 mounted.destroy();assert.equal(mounted.element.removed,true);
});
test('rejects executable or unknown presentation control types',()=>{
 assert.throws(()=>mountElement(container,{...spec,inputs:[{id:'x',label:'x',type:'script'}]},{invoke:async()=>({})}),/unsupported_input/);
});
test('workspace mounts only specs for active elements and cleans them up',()=>{
 const ws=mountWorkspace(container,{kind:'workspace',children:[{element_id:'demo.search'},{element_id:'missing'}]},[spec],{invoke:async()=>({})});
 assert.equal(ws.mounted.length,1);ws.destroy();assert.equal(ws.mounted[0].element.removed,true);
});
