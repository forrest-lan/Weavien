const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.resolve(__dirname,'..');

function load(file, extra={}) {
  const source=fs.readFileSync(path.join(root,file),'utf8').replace(/^export /gm,'');
  const context={console,Map,Set,Object,Array,String,Number,Boolean,TypeError,Promise,setTimeout,clearTimeout,...extra};
  vm.createContext(context);
  vm.runInContext(source,context);
  return context;
}

test('shared range utilities normalize and map with boundary affinity',()=>{
  const c=load('js/editor/cm/range_utils.js',{});
  assert.deepEqual({...c.normalizeRange({from:'2',to:'4'})},{from:2,to:4});
  assert.equal(c.normalizeRange({from:-1,to:4}),null);
  const changes={mapPos:(position,bias)=>position+bias};
  assert.deepEqual({...c.mapRange({from:3,to:5},changes,-1,1)},{from:2,to:6});
});

test('renderer extension exposure shares the canonical render registry',()=>{
  const c=load('js/render/registry.js',{});
  const registered=new Map();
  const registry={register:(name,value)=>{registered.set(name,value);return()=>{};},get:name=>registered.get(name)||null};
  const target={};
  const api=c.exposeRendererExtensionAPI(registry,target);
  assert.equal(target.WeavienExtensions,api);
  api.registerRenderer('sample',()=>null);
  assert.equal(api.hasRenderer('sample'),true);
  assert.equal(api.hasRenderer('missing'),false);
});

test('secondary-window appearance sync never blocks template editor rendering',()=>{
  const source=fs.readFileSync(path.join(root,'js/shell/standalone_appearance.js'),'utf8');
  const body={dataset:{},style:{setProperty(){}}};
  const context={console,document:{body},window:{addEventListener(){},focus(){},pywebview:null}};
  vm.createContext(context);
  assert.doesNotThrow(()=>vm.runInContext(source,context));
  assert.equal(body.dataset.theme,'light');
});

test('AI settings consume Python-owned defaults instead of a duplicate JS table',()=>{
  const source=fs.readFileSync(path.join(root,'js/shell/ai_dialog.js'),'utf8');
  assert.doesNotMatch(source,/WEAVIEN_AI_DEFAULTS/);
  assert.match(source,/result\.defaults \|\| aiDefaults/);
  assert.match(source,/if \(!result\?\.ok\) \{[\s\S]*?return false;/);
});


test('external file watching is owned by the Python runtime service',()=>{
  const main=fs.readFileSync(path.join(root,'js/main.js'),'utf8');
  assert.match(main,/file_sync_state/);
  assert.match(main,/file_sync_apply/);
  assert.doesNotMatch(main,/startExternalFileSync/);
  assert.equal(fs.existsSync(path.join(root,'js/shell/external_file_sync.js')),false);
});

