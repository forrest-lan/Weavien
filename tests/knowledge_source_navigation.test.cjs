const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');

const source=fs.readFileSync(path.join(__dirname,'../js/plugins/knowledge_library_panel.js'),'utf8')
  .replace(/^import .*;\n/,'').replace(/export /g,'');

class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.events={};this.className='';this.textContent='';this.disabled=false;this.title='';}
  appendChild(child){this.children.push(child);return child;}
  addEventListener(name,fn){this.events[name]=fn;}
  replaceChildren(...children){this.children=[...children];}
  querySelectorAll(tag){return this.children.flatMap(child=>[...(child.tagName===tag?[child]:[]),...child.querySelectorAll(tag)]);}
}

function panelHarness(){
  const document={createElement:tag=>new Element(tag)};
  const context={document};vm.createContext(context);vm.runInContext(source,context);
  return context;
}

test('knowledge search result invokes the shared source-open callback',()=>{
  const h=panelHarness(),container=new Element('div'),opened=[];
  const item={path:'C:/isolated/source.md',title:'source',heading:'B2 heading',snippet:'blue heron evidence'};
  h.renderKnowledgeResults(container,[item],{onOpenSource:source=>opened.push(source)});
  const card=container.children[0];
  assert.ok(card.children.some(child=>child.className==='plugin-knowledge-card-path'&&child.textContent===item.path));
  const button=card.querySelectorAll('button')[0];
  assert.equal(button.textContent,'打开来源');
  button.events.click({stopPropagation(){}});
  assert.deepEqual(opened,[item]);
});

test('search result without a path exposes no misleading open-source action',()=>{
  const h=panelHarness(),container=new Element('div');
  h.renderKnowledgeResults(container,[{title:'no path',snippet:'not navigable'}],{onOpenSource(){}});
  assert.equal(container.children[0].querySelectorAll('button').length,0);
});
