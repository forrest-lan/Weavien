const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../js/daily/daily_workbench.js'), 'utf8')
  .replace(/export /g, '');
const context = { console, Date, Math, JSON, Object, Array, Number, String, Boolean, Promise, isNaN };
vm.createContext(context);
vm.runInContext(source, context);

const settle = async (rounds = 6) => {
  for (let i = 0; i < rounds; i += 1) await new Promise(resolve => setTimeout(resolve, 0));
};

class Element {
  constructor(tag = 'div') {
    this.tagName = tag;
    this.children = [];
    this.textContent = '';
    this.value = '';
    this.checked = false;
    this.hidden = false;
    this.disabled = false;
    this.title = '';
    this.className = '';
    this.type = '';
    this.dataset = {};
    this.style = {};
    this.listeners = {};
    this.classList = { add() {}, remove() {}, toggle() {}, contains() { return false; } };
  }
  append(...nodes) { for (const node of nodes) this.children.push(node); }
  replaceChildren(...nodes) { this.children = nodes; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  removeEventListener(type, fn) {
    this.listeners[type] = (this.listeners[type] || []).filter(item => item !== fn);
  }
  async fire(type, event = {}) {
    for (const fn of [...(this.listeners[type] || [])]) await fn(event);
  }
}

function findText(node, text) {
  if (node.textContent === text) return node;
  for (const child of node.children) {
    const hit = findText(child, text);
    if (hit) return hit;
  }
  return null;
}

function flatten(node, out = []) {
  out.push(node);
  for (const child of node.children) flatten(child, out);
  return out;
}

function harness({ needsWorkspace = false, openResult = true, savedState = null, texts = {}, now = new Date(2026, 10, 4, 9, 30), settingsGate = null, protocol = null, askAI = null } = {}) {
  const ids = [
    'daily-date', 'daily-greeting', 'daily-inspiration-title', 'daily-inspiration-prompt',
    'daily-source', 'daily-source-text', 'daily-source-meta',
    'daily-task-list', 'daily-task-count', 'daily-hidden-row', 'daily-hidden-summary',
    'daily-restore-hidden', 'daily-recent-list',
    'daily-discovery-list', 'daily-discovery-status', 'daily-discover-refresh', 'daily-discover-ai',
    'daily-generate-briefing', 'daily-ai-briefing-text', 'daily-ai-briefing-status',
    'daily-record-date', 'daily-record-path', 'daily-proposal', 'daily-proposal-text', 'daily-location-actions', 'daily-choose-workspace', 'daily-save-as', 'daily-history', 'daily-history-list', 'daily-intention', 'daily-intention-summary', 'daily-plan-summary', 'daily-open-plan', 'daily-template-manager', 'daily-template-current', 'daily-build-plan', 'daily-plan-status',
    'daily-continue', 'daily-resume', 'daily-skip', 'open-daily-workbench', 'daily-show-on-launch',
  ];
  const elements = new Map(ids.map(id => [id, new Element(id === 'daily-intention' ? 'textarea' : 'div')]));
  const root = new Element('section');
  const settings = [];
  const reads = [];
  const opened = [];
  const navigations = [];
  const statuses = [];
  const runtimeCalls = [];
  const runtimeListeners = {};
  let saved = savedState;
  const templateFiles = new Map([
    ['daily.default', { id: 'daily.default', name: '默认每日模板', builtin: true, content: '# 默认每日工作模板\n\n## 一、今日方向\n' }],
    ['daily.research', { id: 'daily.research', name: '研究工作模板', builtin: true, content: '# 研究工作模板\n\n## 研究问题\n' }],
    ['daily.writing', { id: 'daily.writing', name: '写作工作模板', builtin: true, content: '# 写作工作模板\n\n## 写作目标\n' }],
  ]);

  const runtime = {
    available: true,
    async call(method, ...args) {
      runtimeCalls.push([method, ...args]);
      if (method === 'settings_get') {
        if (settingsGate) await settingsGate;
        return saved;
      }
      if (method === 'settings_set') { settings.push(args[1]); saved = args[1]; return args[1]; }
      if (method === 'daily_template_list') return { ok: true, templates: [...templateFiles.values()].map(({content, ...item}) => item) };
      if (method === 'open_daily_template_window') return { ok: true, native: true };
      if (method === 'daily_record_snapshot') return {ok:true,exists:true,path:'C:/notes/daytaily/2026-11/2026-11-04.md',text:['# 2026-11-04','','磁盘工作记录'].join(String.fromCharCode(10))};
      if (method === 'daily_plan_open' && needsWorkspace && !args[3]) return {ok:false,needsWorkspace:true,error:'选择空间'};
      if (method === 'daily_plan_open') return { ok: true, path: 'C:/user/records/2026-11-04.md' };
      if (method === 'daily_template_read') return templateFiles.has(args[0]) ? { ok: true, ...templateFiles.get(args[0]) } : { ok: false, error: 'missing template' };
      if (method === 'daily_template_save') {
        const id = args[0] || `custom.test-${templateFiles.size}`;
        const item = { id, name: args[1], content: args[2], builtin: false };
        templateFiles.set(id, item);
        return { ok: true, id, name: item.name, builtin: false };
      }
      if (method === 'daily_template_delete') { templateFiles.delete(args[0]); return { ok: true }; }
      if (method === 'workspace_snapshot') {
        const today = new Date(2026, 10, 4, 9, 30).getTime();
        const yesterday = new Date(2026, 10, 3, 21, 0).getTime();
        return {
          ok: true,
          recentDocuments: Object.keys(texts).map((file, index) => ({
            path: file,
            title: `文档${index + 1}`,
            modifiedAt: index === 0 ? yesterday : today,
          })),
          files: [],
        };
      }
      if (method === 'recent_files') return Object.keys(texts);
      if (method === 'read_markdown_text') {
        const file = args[0];
        reads.push(file);
        return texts[file] === undefined
          ? { ok: false, error: 'missing' }
          : { ok: true, path: file, text: texts[file] };
      }
      if (method === 'ai_stream_task') return { ok: true, id: 'daily-briefing-1' };
      if (method === 'ai_cancel') return true;
      return { ok: false, unavailable: true, error: method };
    },
    addEventListener(type, fn) { (runtimeListeners[type] ||= []).push(fn); },
    removeEventListener(type, fn) {
      runtimeListeners[type] = (runtimeListeners[type] || []).filter(item => item !== fn);
    },
  };
  const editor = {
    getLineStart: line => (Number(line) > 0 ? Number(line) * 100 : NaN),
    navigateTo: selection => navigations.push(selection),
    focus: () => {},
  };
  const document = {
    getElementById: id => elements.get(id) || null,
    createElement: tag => new Element(tag),
  };
  const handle = context.setupDailyWorkbench({
    root,
    document,
    runtime,
    protocol,
    askAI,
    editor,
    openDocument: async file => { opened.push(file); if (openResult instanceof Error) throw openResult; return openResult; },
    onStatus: text => statuses.push(text),
    now: () => now,
  });
  return { handle, root, elements, settings, reads, opened, navigations, statuses, runtimeCalls,
    runtimeListeners, templateFiles, getSaved: () => saved };
}

const TEXTS = {
  'C:/notes/alpha.md': [
    '# Alpha',
    '',
    '- [ ] 完成 Alpha 的第一节',
    '- [x] 已完成的历史任务',
    '',
    '今天先整理 Alpha 的结构。',
  ].join('\n'),
  'C:/notes/beta.md': [
    '# Beta',
    '',
    '- [ ] 校对 Beta 数据',
    '',
    'Beta 的结论还需要再核对一遍。',
  ].join('\n'),
};

test('date helpers keep a local day identity and stable rotation', () => {
  assert.equal(context.dateKey(new Date(2026, 10, 4, 23, 59)), '2026-11-04');
  assert.equal(context.addDaysKey('2026-03-01', -1), '2026-02-28');
  assert.equal(context.addDaysKey('2026-12-31', 1), '2027-01-01');
  const first = context.dailyIntention(new Date(2026, 10, 4, 8, 0));
  const second = context.dailyIntention(new Date(2026, 10, 4, 22, 0));
  assert.equal(first[0], second[0]);
  assert.equal(first[1], second[1]);
  const next = context.dailyIntention(new Date(2026, 10, 5, 8, 0));
  assert.notEqual(first[0], next[0]);
  assert.match(context.greetingFor(new Date(2026, 10, 4, 8, 0)), /早上好/);
  assert.match(context.greetingFor(new Date(2026, 10, 4, 20, 0)), /晚上好/);
});

test('markdown task recognition keeps source line numbers and ignores code fences', () => {
  const text = [
    '# 标题',
    '- [ ] 第一项',
    '  - [x] 已完成',
    '  * [ ] 第二项',
    '1. [ ] 有序项',
    '```js',
    '- [ ] 代码块里的示例',
    '```',
    '> - [ ] 引用里的待办',
    '普通文字 - [ ] 不是待办',
  ].join('\n');
  const tasks = context.parseMarkdownTasks(text, 'C:/notes/demo.md');
  assert.deepEqual(Array.from(tasks, task => task.line), [2, 4, 5, 9]);
  assert.deepEqual(Array.from(tasks, task => task.text), ['第一项', '第二项', '有序项', '引用里的待办']);
});

test('markdown task recognition handles CRLF and end-of-file tasks', () => {
  const tasks = context.parseMarkdownTasks('# T\r\n\r\n- [ ] 最后一项', 'C:/notes/crlf.md');
  assert.equal(tasks.length, 1);
  assert.equal(tasks[0].line, 3);
  assert.equal(tasks[0].text, '最后一项');
});

test('task identity survives line moves but not text changes', () => {
  const before = context.parseMarkdownTasks('- [ ] 同一项', 'C:/notes/a.md')[0];
  const after = context.parseMarkdownTasks('intro\n\n- [ ] 同一项', 'C:/notes/a.md')[0];
  assert.notEqual(before.line, after.line);
  assert.equal(before.key, after.key);
  const changed = context.parseMarkdownTasks('- [ ] 同一项（已改写）', 'C:/notes/a.md')[0];
  assert.notEqual(before.key, changed.key);
});

test('ignore and postpone hide only for the intended day', () => {
  const task = context.parseMarkdownTasks('- [ ] 任务', 'C:/notes/a.md')[0];
  const today = '2026-11-04';
  assert.equal(context.taskHidden(task, {}, today), false);
  assert.equal(context.taskHidden(task, { [task.key]: { ignoredOn: today } }, today), true);
  assert.equal(context.taskHidden(task, { [task.key]: { ignoredOn: '2026-11-03' } }, today), false);
  assert.equal(context.taskHidden(task, { [task.key]: { postponedUntil: '2026-11-05' } }, today), true);
  assert.equal(context.taskHidden(task, { [task.key]: { postponedUntil: today } }, today), false);
  const summary = context.hiddenTaskSummary({
    a: { ignoredOn: today },
    b: { postponedUntil: '2026-11-06' },
    c: { ignoredOn: '2026-10-01' },
  }, today);
  assert.equal(summary.ignored, 1);
  assert.equal(summary.postponed, 1);
  assert.equal(summary.total, 2);
});

test('legacy v1 daily state migrates without losing the saved plan', () => {
  const state = context.normalizeDailyState({
    date: '2026-11-03', intention: '旧意图', plan: '旧安排', showOnLaunch: false,
  }, '2026-11-04');
  assert.equal(state.showOnLaunch, false);
  assert.equal(state.days['2026-11-03'].plan, '旧安排');
  assert.equal(state.days['2026-11-04'], undefined);
  const v2 = context.normalizeDailyState({
    version: 2,
    showOnLaunch: true,
    days: { '2026-11-04': { intention: 'i', plan: 'p', updatedAt: '2026-11-04T08:00:00.000Z' }, 'bad': {} },
    taskState: { k: { ignoredOn: '2026-11-04' }, bad: { ignoredOn: 'x' } },
  }, '2026-11-04');
  assert.equal(v2.days['2026-11-04'].plan, 'p');
  assert.equal(v2.days.bad, undefined);
  assert.deepEqual(Object.keys(v2.taskState), ['k']);
});

test('pruning drops stale days and expired hide decisions', () => {
  const today = '2026-11-04';
  const pruned = context.pruneDailyState({
    days: { '2026-11-04': { plan: 'keep' }, '2026-01-01': { plan: 'old' } },
    taskState: {
      stale: { ignoredOn: '2026-10-01' },
      postponed: { postponedUntil: '2026-11-05' },
    },
  }, today);
  assert.deepEqual(Object.keys(pruned.days), ['2026-11-04']);
  assert.deepEqual(Object.keys(pruned.taskState), ['postponed']);
});

test('plan text cites only real tasks with file and line', () => {
  const tasks = context.parseMarkdownTasks('## 清单\n\n- [ ] 校正数字\n', 'C:/notes/report.md');
  const plan = context.buildPlanText({ intention: '完成报告', tasks });
  assert.match(plan, /完成报告/);
  assert.match(plan, /校正数字/);
  assert.match(plan, /report\.md · 第 3 行/);
  const empty = context.buildPlanText({ intention: '', tasks: [] });
  assert.match(empty, /没有未完成的 Markdown 待办/);
  assert.doesNotMatch(empty, /来源：/);
});

test('excerpt selection skips headings, checklists and fenced examples', () => {
  const text = [
    '# 标题',
    '',
    '- [ ] 任务',
    '',
    '这是真正可以引用的一段文字。',
    '```',
    '代码块内容不应该出现',
    '```',
  ].join('\n');
  const excerpt = context.pickExcerpt(text);
  assert.equal(excerpt.line, 5);
  assert.equal(excerpt.text, '这是真正可以引用的一段文字。');
  assert.equal(context.documentTitle(text, 'C:/notes/x.md'), '标题');
  assert.equal(context.documentTitle('', 'C:/notes/x.md'), 'x.md');
  assert.equal(context.documentTitle('', 'C:/notes/x.md', '元数据标题'), '元数据标题');
  const frontMatter = context.pickExcerpt('---\ntitle: 报告\nauthor: 我\n---\n\n这是正文里的第一段文字，足够长。');
  assert.equal(frontMatter.line, 6);
  assert.equal(frontMatter.text, '这是正文里的第一段文字，足够长。');
});

test('modified time labels today, yesterday and older work', () => {
  const now = new Date(2026, 10, 4, 10, 0);
  assert.equal(context.formatModifiedTime(new Date(2026, 10, 4, 8, 5).getTime(), now), '今天 08:05');
  assert.equal(context.formatModifiedTime(new Date(2026, 10, 3, 21, 30).getTime(), now), '昨天 21:30');
  assert.equal(context.formatModifiedTime(new Date(2026, 10, 1, 9, 0).getTime(), now), '3 天前');
  assert.equal(context.formatModifiedTime(0, now), '');
});

test('panel renders real tasks, persists ignore and postpone, and locates the source line', async () => {
  const harnessed = harness({
    savedState: {
      showOnLaunch: true,
      days: { '2026-11-04': { intention: '推进 Alpha', plan: '旧安排', updatedAt: '' } },
      taskState: {},
    },
    texts: TEXTS,
  });
  await harnessed.handle.ready;
  assert.equal(harnessed.root.hidden, false);
  assert.equal(harnessed.elements.get('daily-task-count').textContent, '2');
  assert.equal(harnessed.elements.get('daily-intention').value, '推进 Alpha');
  assert.equal(harnessed.elements.get('daily-plan-summary').textContent, '磁盘工作记录');
  assert.equal(harnessed.settings.length, 0, 'loading must not write settings');

  const alphaTask = findText(harnessed.elements.get('daily-task-list'), '完成 Alpha 的第一节');
  await alphaTask.fire('click');
  await settle();
  assert.deepEqual(harnessed.opened, ['C:/notes/alpha.md']);
  assert.equal(harnessed.navigations.length, 1);
  assert.equal(harnessed.navigations[0].anchor, 300);
  assert.equal(harnessed.navigations[0].head, 300 + '完成 Alpha 的第一节'.length);
  assert.equal(harnessed.root.hidden, true);

  harnessed.elements.get('open-daily-workbench').fire('click');
  await settle();
  assert.equal(harnessed.root.hidden, false);
  assert.equal(harnessed.elements.get('daily-task-count').textContent, '2');

  const ignore = findText(harnessed.elements.get('daily-task-list'), '忽略');
  await ignore.fire('click');
  await settle();
  assert.equal(harnessed.elements.get('daily-task-count').textContent, '1');
  const ignoredKey = context.taskKey({ path: 'C:/notes/alpha.md', text: '完成 Alpha 的第一节' });
  const afterIgnore = harnessed.settings.at(-1);
  assert.equal(afterIgnore.taskState[ignoredKey].ignoredOn, '2026-11-04');
  assert.equal(harnessed.elements.get('daily-hidden-row').hidden, false);
  assert.match(harnessed.elements.get('daily-hidden-summary').textContent, /忽略 1 项/);

  const postpone = findText(harnessed.elements.get('daily-task-list'), '推迟');
  await postpone.fire('click');
  await settle();
  const postponedKey = context.taskKey({ path: 'C:/notes/beta.md', text: '校对 Beta 数据' });
  assert.equal(harnessed.settings.at(-1).taskState[postponedKey].postponedUntil, '2026-11-05');
  assert.equal(harnessed.elements.get('daily-task-count').textContent, '0');

  await harnessed.elements.get('daily-restore-hidden').fire('click');
  await settle();
  assert.equal(harnessed.elements.get('daily-task-count').textContent, '2');
  assert.equal(Object.keys(harnessed.settings.at(-1).taskState).length, 0);
});

test('panel builds and persists a plan summary without exposing a Markdown editor', async () => {
  const harnessed = harness({ savedState: null, texts: TEXTS });
  await harnessed.handle.ready;
  harnessed.elements.get('daily-intention').value = '完成 Alpha 初稿';
  await harnessed.elements.get('daily-build-plan').fire('click');
  await settle();
  for (const listener of [...(harnessed.runtimeListeners['ai:stream'] || [])]) {
    listener({ detail: { id: 'daily-briefing-1', type: 'done', complete: true,
      text: '一、今日成果\\n- 完成 Alpha 初稿\\n二、建议步骤\\n1. 完成 Alpha 的第一节（alpha.md · 第 3 行）' } });
  }
  await settle();
  const plan = harnessed.handle.getState().days['2026-11-04'].plan;
  assert.match(plan, /完成 Alpha 初稿/);
  assert.match(plan, /完成 Alpha 的第一节/);
  assert.match(harnessed.elements.get('daily-proposal-text').textContent, /完成 Alpha 初稿/);
  assert.equal(harnessed.elements.get('daily-plan-summary').textContent, '磁盘工作记录');
  assert.equal(harnessed.elements.has('daily-plan'), false);
  const saved = harnessed.settings.at(-1);
  assert.equal(saved.days['2026-11-04'].plan, plan);
  assert.equal(saved.days['2026-11-04'].intention, '完成 Alpha 初稿');
});

test('a late launch-state refresh cannot reopen the panel after a tab action', async () => {
  let releaseSettings;
  const settingsGate = new Promise(resolve => { releaseSettings = resolve; });
  const harnessed = harness({ settingsGate, texts: TEXTS });
  await settle();
  harnessed.handle.dismiss();
  assert.equal(harnessed.root.hidden, true);

  releaseSettings();
  await harnessed.handle.ready;
  assert.equal(harnessed.root.hidden, true, 'pending startup refresh must respect the dismissal');

  await harnessed.handle.open();
  assert.equal(harnessed.root.hidden, false, 'the header trigger must be able to reopen it later');
});

test('continue, resume, skip, launch toggle and header trigger reuse the existing open flow', async () => {
  const harnessed = harness({ savedState: { showOnLaunch: true, days: {}, taskState: {} }, texts: TEXTS });
  await harnessed.handle.ready;

  await harnessed.elements.get('daily-resume').fire('click');
  await settle();
  assert.deepEqual(harnessed.opened, ['C:/notes/alpha.md']);
  const resumed = harnessed.navigations.at(-1);
  assert.equal(resumed.anchor, 600);
  assert.equal(resumed.head, 600 + '今天先整理 Alpha 的结构。'.length);
  assert.equal(harnessed.elements.get('daily-resume').disabled, false);

  harnessed.handle.open();
  await settle();
  await harnessed.elements.get('daily-skip').fire('click');
  await settle();
  assert.equal(harnessed.root.hidden, true);
  assert.equal(harnessed.settings.at(-1).showOnLaunch, false);

  harnessed.elements.get('daily-show-on-launch').checked = true;
  await harnessed.elements.get('daily-show-on-launch').fire('change', { target: { checked: true } });
  await settle();
  assert.equal(harnessed.settings.at(-1).showOnLaunch, true);

  await harnessed.elements.get('open-daily-workbench').fire('click');
  await settle();
  assert.equal(harnessed.root.hidden, false);
});

test('the source quote opens the original document at the quoted line', async () => {
  const harnessed = harness({ savedState: null, texts: TEXTS });
  await harnessed.handle.ready;
  const source = harnessed.elements.get('daily-source');
  assert.equal(source.hidden, false);
  assert.match(harnessed.elements.get('daily-source-text').textContent, /今天先整理 Alpha 的结构。/);
  assert.match(harnessed.elements.get('daily-source-meta').textContent, /alpha\.md|《Alpha》/);
  await harnessed.elements.get('daily-source-text').fire('click');
  await settle();
  assert.deepEqual(harnessed.opened, ['C:/notes/alpha.md']);
  assert.equal(harnessed.navigations.at(-1).anchor, 600);
});

test('a saved ignore decision survives a reload for the same day only', async () => {
  const key = context.taskKey({ path: 'C:/notes/alpha.md', text: '完成 Alpha 的第一节' });
  const harnessed = harness({
    savedState: {
      showOnLaunch: true,
      days: { '2026-11-04': { intention: '', plan: '', updatedAt: '' } },
      taskState: { [key]: { ignoredOn: '2026-11-04' } },
    },
    texts: TEXTS,
  });
  await harnessed.handle.ready;
  assert.equal(harnessed.elements.get('daily-task-count').textContent, '1');
  assert.match(harnessed.elements.get('daily-hidden-summary').textContent, /忽略 1 项/);
  assert.equal(findText(harnessed.elements.get('daily-task-list'), '完成 Alpha 的第一节'), null);
});

test('yesterday plan and launch preference load without leaking into today', async () => {
  const harnessed = harness({
    savedState: {
      showOnLaunch: false,
      days: { '2026-11-03': { intention: '昨天意图', plan: '昨天的安排', updatedAt: '2026-11-03T08:00:00.000Z' } },
      taskState: {},
    },
    texts: TEXTS,
  });
  await harnessed.handle.ready;
  assert.equal(harnessed.root.hidden, true);
  assert.equal(harnessed.elements.get('daily-intention').value, '');
  assert.equal(harnessed.elements.get('daily-plan-summary').textContent, '磁盘工作记录');
  assert.equal(harnessed.elements.get('daily-show-on-launch').checked, false);
});

test('browser mode degrades without inventing documents or tasks', async () => {
  const elements = new Map();
  const root = new Element('section');
  const document = { getElementById: id => elements.get(id) || null, createElement: tag => new Element(tag) };
  const handle = context.setupDailyWorkbench({
    root,
    document,
    runtime: { available: false, call: async () => ({ ok: false, unavailable: true }) },
    editor: {},
    openDocument: async () => false,
    now: () => new Date(2026, 10, 4, 9, 30),
  });
  await handle.ready;
  assert.equal(root.hidden, false);
  assert.equal(handle.getTasks().length, 0);
  assert.equal(handle.getDocuments().length, 0);
});

test('dispose is idempotent, removes fixed listeners and prevents reopening', async () => {
  const harnessed = harness({ savedState: null, texts: TEXTS });
  await harnessed.handle.ready;
  const launch = harnessed.elements.get('open-daily-workbench');
  assert.equal((launch.listeners.click || []).length, 1);

  harnessed.handle.dispose();
  harnessed.handle.dispose();
  assert.equal(harnessed.root.hidden, true);
  assert.equal((launch.listeners.click || []).length, 0);

  await launch.fire('click');
  assert.equal(harnessed.root.hidden, true);
  assert.equal(await harnessed.handle.refresh(), false);
});

test('dispose cancels an active Daily AI request and removes its stream listener', async () => {
  const harnessed = harness({ savedState: null, texts: TEXTS });
  await harnessed.handle.ready;
  await harnessed.elements.get('daily-generate-briefing').fire('click');
  await settle();
  assert.equal((harnessed.runtimeListeners['ai:stream'] || []).length, 1);

  harnessed.handle.dispose();
  await settle();
  assert.equal((harnessed.runtimeListeners['ai:stream'] || []).length, 0);
  assert.equal(harnessed.runtimeCalls.some(call => call[0] === 'ai_cancel' && call[1] === 'daily-briefing-1'), true);
});


test('knowledge synthesis prompt is source-grounded, structured, and never authorizes writes', () => {
  const prompt = context.buildKnowledgeSynthesisPrompt([
    {
      title: '原子自组织研究',
      path: 'C:/research/atoms.md',
      headingPath: '实验模型 / 稳定性',
      snippet: '不同元素之间的相互作用可能形成稳定结构。',
    },
    {
      title: '开放计算体系',
      path: 'C:/research/open-computing.md',
      snippet: '功能单元通过外部契约建立协作关系。',
    },
    { title: '无来源摘录', snippet: '不能被采纳' },
  ], '自治单元与复杂系统');

  assert.match(prompt, /主题：自治单元与复杂系统/);
  assert.match(prompt, /\[S1\] 原子自组织研究/);
  assert.match(prompt, /C:\/research\/atoms\.md/);
  assert.match(prompt, /实验模型 \/ 稳定性/);
  assert.match(prompt, /\[S2\] 开放计算体系/);
  assert.doesNotMatch(prompt, /不能被采纳/);
  assert.match(prompt, /事实/);
  assert.match(prompt, /AI 推断/);
  assert.match(prompt, /分歧、证据缺口与待核实问题/);
  assert.match(prompt, /不要修改、创建、移动或保存文件/);
  assert.equal(context.buildKnowledgeSynthesisPrompt([], '主题'), '');
});

test('knowledge synthesis prompt bounds the number and size of supplied sources', () => {
  const prompt = context.buildKnowledgeSynthesisPrompt(
    Array.from({ length: 9 }, (_, index) => ({
      title: `资料${index + 1}`,
      path: `C:/research/${index + 1}.md`,
      snippet: '摘录'.repeat(700),
    })),
    '研究主题',
  );
  assert.match(prompt, /\[S5\] 资料5/);
  assert.doesNotMatch(prompt, /\[S6\] 资料6/);
  assert.ok(prompt.length <= 3000);
});


test('related knowledge can be handed to AI as a source-grounded synthesis draft', async () => {
  const prompts = [];
  const protocol = {
    async runProductCommand(command, query, limit) {
      assert.equal(command, 'knowledge.discover_related');
      assert.equal(query, '整理自治单元研究');
      assert.equal(limit, 5);
      return {
        ok: true,
        result: {
          citations: [
            {
              title: '原子自组织',
              path: 'C:/research/atoms.md',
              headingPath: '稳定性',
              snippet: '原子通过相互作用形成结构。',
            },
            {
              title: '开放计算',
              path: 'C:/research/computing.md',
              snippet: '功能单元通过契约协作。',
            },
          ],
        },
      };
    },
  };
  const harnessed = harness({
    texts: TEXTS,
    protocol,
    askAI: async prompt => { prompts.push(prompt); return true; },
  });
  await harnessed.handle.ready;
  harnessed.elements.get('daily-intention').value = '整理自治单元研究';
  await harnessed.elements.get('daily-discover-refresh').fire('click');
  await settle();

  assert.equal(harnessed.elements.get('daily-discover-ai').disabled, false);
  await harnessed.elements.get('daily-discover-ai').fire('click');
  assert.equal(prompts.length, 1);
  assert.match(prompts[0], /核心观点提炼/);
  assert.match(prompts[0], /\[S1\] 原子自组织/);
  assert.match(prompts[0], /\[S2\] 开放计算/);
  assert.match(prompts[0], /不要修改、创建、移动或保存文件/);
});

test('discovery UI explains that the topic comes from the daily intention', () => {
  const html = require('node:fs').readFileSync(
    require('node:path').join(__dirname, '../index.html'), 'utf8'
  );
  const bridge = require('node:fs').readFileSync(
    require('node:path').join(__dirname, '../public/bridge/main.html'), 'utf8'
  );
  for (const source of [html, bridge]) {
    assert.match(source, /提炼观点与摘要/);
    assert.match(source, /可在下方填写研究主题/);
  }
});


test('daily state stores template identifiers only; template bodies live outside settings', () => {
  const normalized = context.normalizeDailyState({
    templates: [{ id: 'custom.legacy', name: '旧模板', content: '# 旧模板' }],
    defaultTemplateId: 'custom.research-x',
    days: { '2026-11-07': { intention: '研究', plan: '## 今日研究', templateId: 'custom.research-x' } },
  }, '2026-11-07');
  assert.equal(Object.hasOwn(normalized, 'templates'), false);
  assert.equal(normalized.defaultTemplateId, 'custom.research-x');
  assert.equal(context.dayState(normalized, '2026-11-07').plan, '## 今日研究');
  assert.equal(normalized.days['2026-11-07'].templateId, 'custom.research-x');
});

test('invalid global default template falls back to the built-in default', () => {
  const normalized = context.normalizeDailyState({
    templates: [{ id: 'custom.one', name: '模板一', content: '内容' }],
    defaultTemplateId: 'missing.template',
  });
  assert.equal(normalized.defaultTemplateId, 'daily.default');
});

test('daily workbench is a first-class closable content tab after the sidebar', () => {
  const html = require('node:fs').readFileSync(
    require('node:path').join(__dirname, '../index.html'), 'utf8'
  );
  const dailyStart = html.indexOf('<section id="daily-workbench"');
  const tabsStart = html.indexOf('<div id="document-tabs"');
  const tabsEnd = html.indexOf('</div>', html.indexOf('</div>', tabsStart) + 6) + 6;
  const sidebarStart = html.indexOf('<aside id="sidebar"');
  const ofesStart = html.indexOf('<section id="ofes-workspace"');
  const editorStart = html.indexOf('<section id="editor-workspace"');
  assert.ok(dailyStart > sidebarStart);
  assert.ok(dailyStart > ofesStart);
  assert.ok(dailyStart < editorStart);
  assert.doesNotMatch(html.slice(tabsStart, tabsEnd), /id="daily-workbench"/);
  assert.match(html, /id="daily-template-manager"/);
  assert.doesNotMatch(html, /id="daily-template-select"/);
  assert.doesNotMatch(html, /id="daily-template-save"/);
});


test('templates load from separate Markdown runtime endpoints and legacy custom templates migrate to files', async () => {
  const harnessed = harness({
    savedState: {
      version: 2, showOnLaunch: true,
      templates: [{ id: 'custom.legacy-one', name: '旧模板', content: '# 旧模板\n\n## 旧内容' }],
      defaultTemplateId: 'custom.legacy-one', days: {}, taskState: {},
    },
    texts: TEXTS,
  });
  await harnessed.handle.ready;
  const methods = harnessed.runtimeCalls.map(item => item[0]);
  assert.ok(methods.includes('daily_template_list'));
  assert.ok(!methods.includes('daily_template_read'));
  assert.ok(methods.includes('daily_template_save'));
  assert.ok(harnessed.settings.some(item => !Object.hasOwn(item, 'templates')));
  assert.equal(harnessed.elements.get('daily-plan-summary').textContent, '磁盘工作记录');
});



test('Daily template controls open a separate manager and applied templates update the read-only summary', async () => {
  const harnessed = harness();
  await harnessed.handle.ready;
  harnessed.handle.getState().days['2026-11-04'].plan = '当前每日安排';
  await harnessed.elements.get('daily-template-manager').fire('click');
  await settle();
  const openCall = harnessed.runtimeCalls.find(call => call[0] === 'open_daily_template_window');
  assert.ok(openCall);
  assert.equal(openCall[1].currentPlan, '当前每日安排');
  const handler = (harnessed.runtimeListeners['daily:templateApplied'] || [])[0];
  assert.equal(typeof handler, 'function');
  handler({ detail: { id: 'daily.research', name: '研究工作模板', content: '# 新的研究安排' } });
  await settle();
  assert.equal(harnessed.elements.get('daily-plan-summary').textContent, '磁盘工作记录');
  assert.equal(harnessed.elements.get('daily-proposal-text').textContent, '# 新的研究安排');
  assert.ok(!harnessed.runtimeCalls.some(c=>c[0]==='daily_plan_write'));
  assert.equal(harnessed.handle.getState().days['2026-11-04'].templateId, 'daily.default');
  assert.equal(harnessed.elements.has('daily-plan'), false);
});

test('daily plan waits for shell open and dismisses Daily without runtime event delivery', async()=>{
 const h=harness(); await h.handle.ready;
 await h.elements.get('daily-open-plan').fire('click'); await settle();
 assert.deepEqual(h.opened,['C:/user/records/2026-11-04.md']);
 assert.equal(h.root.hidden,true);
 const call=h.runtimeCalls.find(c=>c[0]==='daily_plan_open'); assert.equal(call[3],false);
 assert.ok(h.statuses.some(s=>s==='已在主编辑器打开每日安排。'));
});

for (const result of [false,new Error('读取失败')]) {
 test('failed daily editor open preserves Daily and reports failure: '+String(result),async()=>{
  const h=harness({openResult:result}); await h.handle.ready;
  await h.elements.get('daily-open-plan').fire('click'); await settle();
  assert.equal(h.root.hidden,false);
  assert.ok(!h.statuses.some(s=>s==='已在主编辑器打开每日安排。'));
 });
}


test('missing workspace offers choose or save as without opening a hidden record',async()=>{
 const h=harness({needsWorkspace:true});await h.handle.ready;
 await h.elements.get('daily-open-plan').fire('click');await settle();
 assert.equal(h.opened.length,0);assert.equal(h.elements.get('daily-location-actions').hidden,false);
 await h.elements.get('daily-save-as').fire('click');await settle();
 assert.equal(h.runtimeCalls.filter(c=>c[0]==='daily_plan_open').at(-1)[4],'save_as');
 assert.equal(h.opened.length,1);
});
