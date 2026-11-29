/** Quick Capture: one small popup, one append-only Markdown file in the chosen workspace. */
export function setupNoteCapsule({ runtime, document, onStatus = () => {}, onWorkspaceChanged = () => {} }) {
  const $ = id => document.getElementById(id);
  const overlay = $('note-capsule-overlay');
  const input = $('note-capsule-input');
  const save = $('note-capsule-save');
  const status = $('note-capsule-status');
  let busy = false;
  let previousFocus = null;
  if (!overlay || !input || !save) return;

  const open = () => {
    previousFocus = document.activeElement;
    overlay.hidden = false;
    status.textContent = '';
    input.focus();
  };
  const close = () => {
    if (busy) return;
    overlay.hidden = true;
    previousFocus?.focus?.();
  };
  const submit = async () => {
    const content = input.value.trim();
    if (!content || busy) return;
    busy = true;
    save.disabled = true;
    status.textContent = '保存中…';
    try {
      let result = await runtime.call('append_note_capsule', content);
      if (result?.needsWorkspace) {
        status.textContent = '请先选择工作空间…';
        const selected = await runtime.call('choose_working_directory');
        if (selected?.ok && !selected.cancelled && selected.workspaceDirectory) {
          result = await runtime.call('append_note_capsule', content);
        } else {
          status.textContent = '未选择工作空间，速记尚未保存。';
          return;
        }
      }
      if (!result?.ok) throw new Error(result?.error || '保存失败');
      input.value = '';
      onStatus('速记已保存');
      onWorkspaceChanged();
      overlay.hidden = true;
      previousFocus?.focus?.();
    } catch (error) {
      status.textContent = `保存失败：${error?.message || error}`;
    } finally {
      busy = false;
      save.disabled = false;
    }
  };
  $('daily-quick-capture')?.addEventListener('click', open);
  $('note-capsule-close')?.addEventListener('click', close);
  save.addEventListener('click', () => void submit());
  overlay.addEventListener('click', event => { if (event.target === overlay) close(); });
  window.addEventListener('keydown', event => {
    const mod = event.ctrlKey || event.metaKey;
    if (mod && event.shiftKey && !event.altKey && event.key.toLowerCase() === 'n') {
      event.preventDefault(); event.stopPropagation(); open(); return;
    }
    if (overlay.hidden) return;
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(); }
    else if (mod && event.key === 'Enter') { event.preventDefault(); event.stopPropagation(); void submit(); }
  }, true);
  return { open, close, submit };
}
