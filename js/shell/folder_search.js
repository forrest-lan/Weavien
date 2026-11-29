import { filePathKey } from "./workspace_files_panel.js";

/** Backend columns are 1-based UTF-16 in LF-normalized text, never Python offsets. */
export function searchResultRange(text, result) {
  const lines = String(text).split("\n");
  const line = Number(result.line), column = Number(result.column);
  if (!Number.isInteger(line) || !Number.isInteger(column) || line < 1 || line > lines.length || column < 1 || column > lines[line - 1].length + 1) return null;
  let from = column - 1;
  for (let i = 0; i < line - 1; i++) from += lines[i].length + 1;
  const to = from + result.match.length;
  const splitsSurrogate = offset => offset > 0 && /[\uD800-\uDBFF]/.test(text[offset - 1]) && /[\uDC00-\uDFFF]/.test(text[offset] || "");
  if (splitsSurrogate(from) || splitsSurrogate(to) || text.slice(from, to) !== result.match) return null;
  return { from, to };
}

export async function navigateSearchResult({ editor, openPath, getActiveDocument, result }) {
  if (!await openPath(result.path)) return false;
  if (filePathKey(getActiveDocument()?.path) !== filePathKey(result.path)) return false;
  const range = searchResultRange(editor.getText(), result);
  if (!range) throw new Error("文件内容已变化，请重新搜索后定位");
  return editor.navigateTo(range);
}

/** A source excerpt is plain Markdown, with a human-readable provenance line. */
export function formatSourceExcerpt(result, { maxLength = 1000 } = {}) {
  const raw = String(result?.snippet ?? result?.match ?? "").trim();
  const excerpt = raw.length > maxLength ? `${raw.slice(0, maxLength)}…` : raw;
  const source = String(result?.relativePath || result?.path || "未知文件").replace(/[\r\n]+/g, " ");
  const line = Number.isInteger(Number(result?.line)) && Number(result.line) > 0 ? `:${Number(result.line)}` : "";
  return `> ${excerpt.replace(/\r?\n/g, "\n> ")}\n\n来源：${source}${line}`;
}

async function copyExcerpt(text) {
  try {
    if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(text); return true; }
  } catch { /* use desktop-compatible fallback */ }
  const area = document.createElement("textarea");
  area.value = text;
  area.readOnly = true;
  area.style.cssText = "position:fixed;left:-9999px;top:0";
  document.body.appendChild(area);
  area.select();
  let copied = false;
  try { copied = Boolean(document.execCommand?.("copy")); } finally { area.remove(); }
  return copied;
}

export function createFolderSearch({ runtime, editor, openPath, getActiveDocument, setStatus }) {
  const dialog = document.createElement("dialog");
  dialog.className = "folder-search-dialog";
  dialog.setAttribute("aria-label", "在文件夹中查找");
  dialog.innerHTML = `<form method="dialog"><strong>在文件夹中查找</strong><button value="close" aria-label="关闭">×</button></form>
    <div class="folder-search-scope"></div><button type="button" data-action="choose">选择文件夹…</button>
    <label>搜索内容（不区分大小写，可跨行）<textarea rows="2" maxlength="10000" placeholder="输入搜索内容；Ctrl+Enter 开始搜索"></textarea></label>
    <button type="button" data-action="search">搜索</button><button type="button" data-action="cancel" disabled>取消搜索</button>
    <div class="folder-search-status" role="status"></div><div class="folder-search-results" aria-label="搜索结果"></div>`;
  document.body.appendChild(dialog);
  const query = dialog.querySelector("textarea");
  const scope = dialog.querySelector(".folder-search-scope");
  scope.setAttribute("aria-label", "当前搜索目录");
  scope.title = "仅搜索显示目录内受支持的文本文件（不含 Word/PDF）";
  const status = dialog.querySelector(".folder-search-status");
  const results = dialog.querySelector(".folder-search-results");
  const search = dialog.querySelector('[data-action="search"]');
  const cancel = dialog.querySelector('[data-action="cancel"]');
  const choose = dialog.querySelector('[data-action="choose"]');
  let jobId = null, busy = false, count = 0, navigating = false;
  let documentPath = null;
  const errorText = error => /[\u3400-\u9fff]/.test(error.message || String(error)) ? (error.message || String(error)) : "操作未完成，请重试";
  const report = error => { status.textContent = `搜索失败：${errorText(error)}`; };
  function setBusy(value) { busy = value; search.disabled = value; choose.disabled = value; cancel.disabled = !value; }
  async function cancelSearch() { if (jobId) await runtime.call("folder_search_cancel", jobId); }
  async function chooseDirectory() {
    const value = await runtime.call("choose_working_directory");
    if (!value?.ok) throw new Error(value?.error || "选择失败");
    if (!value.cancelled) scope.textContent = value.directory;
    return !value.cancelled;
  }
  async function poll() {
    try {
      const value = await runtime.call("folder_search_poll", jobId);
      if (!value?.ok) throw new Error(value?.error || "搜索失败");
      for (const result of value.results.slice(count)) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "folder-search-result";
        button.textContent = `${result.relativePath}:${result.line}:${result.column} · ${result.snippet}`;
        button.title = result.path;
        button.addEventListener("click", async () => {
          if (navigating) return;
          navigating = true;
          try {
            if (await navigateSearchResult({ editor, openPath, getActiveDocument, result })) dialog.close();
          } catch (error) { report(error); setStatus(errorText(error)); }
          finally { navigating = false; }
        });
        const row = document.createElement("div");
        row.className = "folder-search-result-row";
        row.style.cssText = "display:flex;align-items:center;gap:6px";
        button.style.flex = "1";
        const copy = document.createElement("button");
        copy.type = "button";
        copy.textContent = "复制摘录";
        copy.title = "复制带文件名和行号的 Markdown 摘录，不切换文档";
        copy.addEventListener("click", async () => {
          try {
            if (!await copyExcerpt(formatSourceExcerpt(result))) throw new Error("剪贴板不可用");
            setStatus("已复制资料摘录及出处");
          } catch (error) { report(error); }
        });
        const insert = document.createElement("button");
        insert.type = "button";
        insert.textContent = "插入正文";
        insert.title = "将摘录插入打开搜索时的文档，不切换到资料文件";
        insert.addEventListener("click", () => {
          const active = getActiveDocument?.();
          if (!documentPath || filePathKey(active?.path) !== filePathKey(documentPath)) {
            setStatus("目标文档已切换，请重新打开搜索后插入");
            return;
          }
          const selection = editor.getSelection?.();
          if (!selection || !Number.isInteger(selection.from) || !Number.isInteger(selection.to)) {
            setStatus("无法确定插入位置"); return;
          }
          const from = Math.min(selection.from, selection.to), to = Math.max(selection.from, selection.to);
          const length = editor.getDocumentLength?.() ?? editor.getText().length;
          if (from < 0 || to > length) { setStatus("插入位置已失效，请重试"); return; }
          const excerpt = formatSourceExcerpt(result);
          editor.applyChanges({ from, to, insert: excerpt }, { origin: "shell:source.excerpt" });
          editor.setSelection?.({ anchor: from + excerpt.length });
          setStatus("资料摘录已插入正文，可使用 Ctrl+Z 撤销");
          dialog.close();
        });
        row.append(button, copy, insert);
        results.appendChild(row);
      }
      count = value.results.length;
      const summary = value.cancelled ? "已取消" : value.error ? "搜索失败" : value.done ? (count ? "搜索完成" : "未找到匹配项") : "正在搜索…";
      status.textContent = `${summary} · ${count} 个匹配项${value.limited ? " · 已达到 500 项上限" : ""}${value.error ? ` · ${value.error}` : ""}`;
      if (value.done) { jobId = null; setBusy(false); }
      else setTimeout(() => void poll(), 150);
    } catch (error) { await cancelSearch().catch(() => {}); jobId = null; setBusy(false); report(error); }
  }
  async function start() {
    if (busy || !query.value) return;
    setBusy(true);
    results.replaceChildren(); count = 0;
    status.textContent = "正在搜索…";
    try {
      const value = await runtime.call("folder_search_start", query.value, 500, documentPath);
      if (!value?.ok) throw new Error(value?.error || "搜索失败");
      jobId = value.id;
      scope.textContent = value.directory;
      if (!dialog.open) await cancelSearch();
      void poll();
    } catch (error) { setBusy(false); report(error); }
  }
  search.addEventListener("click", () => void start());
  cancel.addEventListener("click", () => void cancelSearch().catch(report));
  choose.addEventListener("click", () => void chooseDirectory().catch(report));
  dialog.addEventListener("close", () => void cancelSearch().catch(report));
  query.addEventListener("keydown", event => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); void start(); }
  });
  return { async open() {
    if (!runtime.available) { setStatus("请在桌面应用中使用文件夹搜索"); return false; }
    if (dialog.open) { query.focus(); return true; }
    documentPath = getActiveDocument?.()?.path || null;
    const value = await runtime.call("folder_search_directory", documentPath);
    if (!value?.ok) throw new Error(value?.error || "读取工作目录失败");
    if (value.needsChoice) {
      status.textContent = value.error || "请选择搜索文件夹";
      if (value.error) setStatus(value.error);
      if (!await chooseDirectory()) return false;
    }
    else if (!busy) scope.textContent = value.directory;
    if (!dialog.open) dialog.showModal();
    query.focus();
    return true;
  } };
}

/** Menus and physical shortcuts share the public Editor search operation. */
export function createSearchCommands({ editor, tempViewManager, folderSearch, setStatus }) {
  const current = replace => {
    if (tempViewManager?.isOpen) { setStatus("请先关闭当前临时编辑视图"); return false; }
    return editor.openSearch({ replace });
  };
  const folder = () => void folderSearch.open().catch(error => {
    const detail = error.message || String(error);
    setStatus(`搜索失败：${/[\u3400-\u9fff]/.test(detail) ? detail : "操作未完成，请重试"}`);
  });
  const menu = () => [
    { separator: true },
    { label: "查找…", shortcut: "Ctrl+F", action: () => showPicker(false) },
  ];
  const showPicker = replace => {
    const dialog = document.createElement("dialog");
    dialog.className = "search-entry-dialog";
    dialog.setAttribute("aria-label", "查找");
    dialog.innerHTML = '<header><strong>查找</strong><button type="button" data-close aria-label="关闭">×</button></header><nav role="tablist" aria-label="查找范围"><button type="button" role="tab" data-mode="find">查找</button><button type="button" role="tab" data-mode="replace">替换</button><button type="button" role="tab" data-mode="folder">当前文件夹</button></nav><input type="search" aria-label="查找内容" placeholder="输入要查找的内容"><input type="text" data-replacement aria-label="替换为" placeholder="替换为" hidden><button type="button" data-run>执行</button>';
    document.body.appendChild(dialog);
    let mode = replace ? "replace" : "find";
    dialog.querySelector("[data-run]").addEventListener("click", () => {
      dialog.close(); dialog.remove();
      if (mode === "folder") folder(); else current(mode === "replace");
    });
    const choose = nextMode => { mode = nextMode; dialog.querySelector("[data-replacement]").hidden = mode !== "replace"; };
    dialog.querySelectorAll("[data-mode]").forEach(button => {
      button.setAttribute("aria-selected", String(button.dataset.mode === (replace ? "replace" : "find")));
      button.addEventListener("click", () => choose(button.dataset.mode));
    });
    dialog.querySelector("input[type=search]").addEventListener("keydown", event => { if (event.key === "Enter") dialog.querySelector("[data-run]").click(); });
    dialog.querySelector("[data-close]").addEventListener("click", () => { dialog.close(); dialog.remove(); });
    dialog.addEventListener("click", event => { if (event.target === dialog) { dialog.close(); dialog.remove(); } });
    dialog.showModal();
    dialog.querySelector("input[type=search]").focus();
  };
  const keydown = event => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
    const key = event.key.toLowerCase();
    if (key !== "f" && !(key === "h" && !event.shiftKey)) return;
    // A separate dialog/TempView retains its own native input search behavior.
    if (tempViewManager?.isOpen || event.target?.closest?.("dialog[open]")) return;
    event.preventDefault();
    event.stopPropagation();
    if (key === "f" && event.shiftKey) showPicker(false);
    else if (key === "h") showPicker(true);
    else showPicker(false);
  };
  return { menu, keydown };
}
