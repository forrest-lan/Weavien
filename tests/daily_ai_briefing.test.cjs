const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../js/daily/daily_workbench.js'), 'utf8').replace(/export /g, '');
const sandbox = { console, Date, Math, JSON, Object, Array, Number, String, Boolean, Promise, isNaN };
vm.createContext(sandbox); vm.runInContext(code, sandbox);
const tick = async () => { for (let i = 0; i < 9; i++) await new Promise(r => setTimeout(r, 0)); };
class E {
  constructor() { this.value = ''; this.textContent = ''; this.children = []; this.listeners = {}; this.hidden = false; this.disabled = false; this.checked = false; }
  addEventListener(type, cb) { (this.listeners[type] ||= []).push(cb); }
  fire(type) { for (const cb of this.listeners[type] || []) cb({}); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
}
function create({ fail = false, saved = null } = {}) {
  const ids = new Map();
  const get = id => { if (!ids.has(id)) ids.set(id, new E()); return ids.get(id); };
  for (const id of ['daily-generate-briefing', 'daily-ai-briefing-text', 'daily-ai-briefing-status','daily-intention','daily-plan']) get(id);
  const listeners = new Map();
  const settings = [];
  const calls = [];
  let current = saved;
  const runtime = {
    available: true,
    addEventListener(event, cb) { (listeners.get(event) || listeners.set(event, new Set()).get(event)).add(cb); },
    removeEventListener(event, cb) { listeners.get(event)?.delete(cb); },
    async call(name, ...args) {
      calls.push([name, ...args]);
      if (name === 'settings_get') return current;
      if (name === 'settings_set') { current = args[1]; settings.push(args[1]); return { ok:true }; }
      if (name === 'daily_template_list') return { ok:true, templates:[{id:'daily.default',name:'默认每日模板',builtin:true},{id:'daily.research',name:'研究工作模板',builtin:true},{id:'daily.writing',name:'写作工作模板',builtin:true}] };
      if (name === 'daily_template_read') return { ok:true, id:args[0], content:'# 默认每日工作模板\n\n## 今日方向\n' };
      if (name === 'workspace_snapshot') return { recentDocuments:[{path:'C:/work/task.md',title:'task.md'}],files:[] };
      if (name === 'read_markdown_text') return { ok:true,text:'# 测试\n- [ ] 完成文章初稿' };
      if (name === 'ai_stream_task') return fail ? { ok:false,error:'model unavailable' } : { ok:true,id:'brief-1' };
      return {ok:false};
    },
    emit(payload) { for (const cb of listeners.get('ai:stream') || []) cb({ detail:payload }); },
  };
  const inst = sandbox.setupDailyWorkbench({ root:new E(), document:{ getElementById:get, createElement:()=>new E() }, runtime, editor:{ focus(){} }, openDocument:async()=>true, now:()=>new Date(2026,10,4,9,0) });
  return {inst,runtime,get,calls,settings};
}
test('AI briefing uses grounded read-only model task, streams, and caches one day', async () => {
  const h = create(); await h.inst.ready;
  h.get('daily-intention').value = '完成报告';
  h.get('daily-generate-briefing').fire('click'); await tick();
  const model = h.calls.find(x=>x[0]==='ai_stream_task');
  assert.ok(model);
  assert.equal(model[1].kind, 'prompt');
  assert.equal(model[1].retrieval.mode, 'off');
  assert.match(model[2].document, /完成文章初稿/);
  h.runtime.emit({id:'other-stream',type:'delta',text:'不相关'});
  h.runtime.emit({id:'brief-1',type:'delta',text:'今日请继续[T1]'});
  h.runtime.emit({id:'brief-1',type:'done',text:'今日请继续[T1]',complete:true});
  await tick();
  assert.equal(h.inst.getState().days['2026-11-04'].briefing, '今日请继续[T1]');
  assert.equal(h.get('daily-ai-briefing-text').textContent, '今日请继续[T1]');
  assert.ok(h.settings.some(x=>x.days['2026-11-04'].briefing === '今日请继续[T1]'));
});
test('model failure keeps previous cached briefing', async () => {
  const h = create({ fail:true, saved: { version:2, showOnLaunch:true, days:{'2026-11-04':{briefing:'昨天的简报',briefingAt:'08:00',updatedAt:''}},taskState:{} }});
  await h.inst.ready;
  assert.equal(h.get('daily-ai-briefing-text').textContent,'昨天的简报');
  h.get('daily-generate-briefing').fire('click'); await tick();
  assert.equal(h.inst.getState().days['2026-11-04'].briefing,'昨天的简报');
  assert.match(h.get('daily-ai-briefing-status').textContent,/model unavailable/);
});
