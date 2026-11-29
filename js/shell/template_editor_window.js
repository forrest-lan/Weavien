import "./standalone_appearance.js";
import { TEMPLATE_EDITOR_MARKUP } from "./template_editor_markup.js";

const root = document.querySelector('#template-root');
root.style.height = '100%';
root.innerHTML = TEMPLATE_EDITOR_MARKUP;
const manager = root.querySelector('.ai-template-manager'); manager.hidden = false;
const form = root.querySelector('form');
const list = root.querySelector('.ai-template-list');
const remove = root.querySelector('[data-template-action="delete"]');
const status = document.createElement('div'); status.id = 'template-status'; status.setAttribute('role', 'status'); manager.append(status);
let api, items = [], baseline = '', saving = false, lastDirtySent = null;
const fields = () => ({
  id: form.elements.template_id.value.trim(), name: form.elements.name.value.trim(),
  description: form.elements.description.value.trim(), prompt: form.elements.prompt.value.trim(),
  scope: form.elements.scope.value, result_mode: form.elements.result_mode.value,
  without_selection: form.elements.without_selection.value, use_nearby: form.elements.use_nearby.checked,
});
const dirty = () => !form.hidden && baseline !== JSON.stringify(fields());
function syncDirtyState() {
  if (!api) return;
  const value = dirty();
  if (value === lastDirtySent) return;
  lastDirtySent = value;
  void api.template_dirty_state(value).catch(report);
}
window.templateEditorCanClose = () => !saving && (!dirty() || window.confirm('模板尚未保存，放弃修改吗？'));
window.templateEditorRequestClosePrompt = () => {
  if (saving) { status.textContent = '正在保存，请稍候。'; return; }
  if (!dirty() || window.confirm('模板尚未保存，仍要关闭并放弃修改吗？')) {
    void api.close_window(true).catch(report);
  }
};
window.templateEditorNotifyMainClose = () => {
  status.textContent = '请先保存或取消未保存的模板修改，再关闭主窗口。';
  window.focus();
};
function fill(item = {}) {
  form.hidden = false;
  for (const [name, value] of Object.entries({template_id:item.id || '', name:item.name || '', description:item.description || '',
    prompt:item.prompt || '', scope:item.scope || 'auto', result_mode:item.result_mode || 'reference', without_selection:item.without_selection || ''})) form.elements[name].value = value;
  form.elements.use_nearby.checked = item.use_nearby ?? true;
  remove.hidden = !item.id || (item.builtin && !item.customized);
  remove.textContent = item.builtin ? '恢复默认' : '删除';
  baseline = JSON.stringify(fields()); form.elements.name.focus(); syncDirtyState();
}
function render() {
  list.replaceChildren();
  for (const item of items) {
    const button = document.createElement('button'); button.type = 'button'; button.className = 'ai-template-list-item';
    const name = document.createElement('strong'); name.textContent = item.name;
    const detail = document.createElement('span'); detail.textContent = `${item.builtin ? (item.customized ? '已自定义' : '内置示例') : '我的模板'} · ${item.description || ''}`;
    button.append(name, detail); button.addEventListener('click', () => { if (window.templateEditorCanClose()) fill(item); }); list.append(button);
  }
}
async function load() { const result = await api.template_list(); if (!Array.isArray(result)) throw new Error(result?.error || '读取模板失败'); items = result; render(); }
window.templateEditorOpen = seed => {
  if (!window.templateEditorCanClose()) {
    status.textContent = '模板内容尚未保存，请先保存或取消后再切换。';
    return false;
  }
  if (seed.action === 'new') fill(seed.template || {}); else { form.hidden = true; status.textContent = '选择左侧模板编辑，或点击新建'; }
  return true;
};
const report = error => { status.textContent = error.message || String(error); };
root.querySelector('[data-template-action="new"]').addEventListener('click', () => { if (window.templateEditorCanClose()) fill(); });
root.querySelector('[data-template-action="close"]').addEventListener('click', () => window.templateEditorRequestClosePrompt());
root.querySelector('[data-template-action="cancel"]').addEventListener('click', () => { if (window.templateEditorCanClose()) { form.hidden = true; syncDirtyState(); } });
form.addEventListener('input', syncDirtyState);
form.addEventListener('change', syncDirtyState);
form.addEventListener('submit', async event => {
  event.preventDefault(); if (saving || !form.reportValidity()) return;
  saving = true; manager.inert = true;
  try {
    const result = await api.template_save(fields());
    if (!result?.ok) throw new Error(result?.error || '保存失败');
    fill(result.template); await load(); status.textContent = '模板已保存，主窗口列表已同步';
  } catch(error) { report(error); } finally { saving = false; manager.inert = false; }
});
remove.addEventListener('click', async () => {
  if (saving) return;
  const item = items.find(i => i.id === fields().id);
  if (!item || !window.templateEditorCanClose() || !window.confirm(item.builtin ? '恢复内置模板默认内容？' : '确定删除此模板？')) return;
  saving = true; manager.inert = true;
  try { const result = await api.template_delete(item.id); if (!result?.ok) throw new Error(result?.error || '删除失败'); form.hidden = true; syncDirtyState(); await load(); status.textContent = item.builtin ? '已恢复默认' : '已删除'; }
  catch(error) { report(error); } finally { saving = false; manager.inert = false; }
});
document.addEventListener('keydown', event => { if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') { event.preventDefault(); if (!form.hidden) form.requestSubmit(); } });
async function start() {
  if (!window.pywebview?.api) await new Promise(resolve => window.addEventListener('pywebviewready', resolve, { once:true }));
  api = window.pywebview.api;
  await load();
  const seed = await api.initial_state(); window.templateEditorOpen(seed);
  syncDirtyState();
}
void start().catch(report);
