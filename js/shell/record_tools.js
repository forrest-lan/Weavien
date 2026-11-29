/** Lightweight, source-first writing aids. No secondary task store. */
export function formatRecordTimestamp(date = new Date(), mode = 'datetime') {
  const pad = n => String(n).padStart(2, '0');
  const day = `${date.getFullYear()}-${pad(date.getMonth()+1)}-${pad(date.getDate())}`;
  const time = `${pad(date.getHours())}:${pad(date.getMinutes())}`;
  return mode === 'date' ? day : mode === 'time' ? time : `${day} ${time}`;
}

export function insertRecordTimestamp(editor, mode = 'datetime', date = new Date()) {
  const selection = editor.getSelection?.();
  if (!selection) return false;
  const from = Math.min(selection.from, selection.to), to = Math.max(selection.from, selection.to);
  const insert = formatRecordTimestamp(date, mode);
  editor.applyChanges({ from, to, insert }, { origin: 'shell:record.timestamp' });
  editor.setSelection({ anchor: from + insert.length });
  return true;
}

export function collectDocumentTasks(text) {
  const tasks = [];
  const regex = /^(\s*(?:[-+*]|\d+[.)])\s+\[)([ xX])(\]\s+)(.*)$/gm;
  let match;
  while ((match = regex.exec(text)) !== null) {
    tasks.push({ from: match.index, checkboxFrom: match.index + match[1].length,
      checked: match[2].toLowerCase() === 'x', title: match[4].trim(),
      line: text.slice(0, match.index).split('\n').length });
  }
  return tasks;
}

export function openDocumentTasks(editor) {
  const dialog = document.createElement('dialog');
  dialog.className = 'folder-search-dialog';
  dialog.setAttribute('aria-label', '当前文档待办');
  const heading = document.createElement('form');
  heading.method = 'dialog';
  const title = document.createElement('strong'); title.textContent = '当前文档待办';
  const close = document.createElement('button'); close.value = 'close'; close.textContent = '×';
  heading.append(title, close);
  const description = document.createElement('p');
  description.textContent = '待办直接来自原文；点击事项返回对应位置。';
  const list = document.createElement('div'); list.className = 'folder-search-results';
  dialog.append(heading, description, list);
  document.body.appendChild(dialog);
  const render = () => {
    list.replaceChildren();
    const tasks = collectDocumentTasks(editor.getText());
    if (!tasks.length) { list.textContent = '当前文档没有 Markdown 待办（- [ ]）。'; return; }
    for (const task of tasks) {
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;align-items:center;gap:8px;margin:6px 0';
      const check = document.createElement('input'); check.type = 'checkbox'; check.checked = task.checked;
      check.setAttribute('aria-label', `完成状态：${task.title}`);
      check.addEventListener('change', () => {
        // Re-read the source so stale offsets cannot silently mutate another line.
        const current = collectDocumentTasks(editor.getText()).find(t => t.from === task.from && t.title === task.title);
        if (!current) { render(); return; }
        editor.applyChanges({ from: current.checkboxFrom, to: current.checkboxFrom + 1,
          insert: check.checked ? 'x' : ' ' }, { origin: 'shell:record.task' });
        render();
      });
      const go = document.createElement('button'); go.type = 'button';
      go.className = 'folder-search-result';
      go.textContent = `${task.line} 行 · ${task.title || '未命名待办'}`;
      go.addEventListener('click', () => { editor.navigateTo({ from: task.from }); dialog.close(); });
      row.append(check, go); list.appendChild(row);
    }
  };
  render();
  dialog.addEventListener('close', () => dialog.remove(), { once: true });
  dialog.showModal();
}
