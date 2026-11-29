import { openMarkdownPreview } from "./shell/markdown_preview.js";
import { installWindowChrome } from "./shell/window_chrome.js";
import { iconMarkup, installUIIcons } from "./shell/ui_icons.js";
import { installDailyEditorRequests } from "./shell/daily_editor_requests.js";
import { readApplicationText, createHostRuntimeClient } from "./host/direct_bridge_client.js";
import { anchorPosition, relativeDocumentPath } from "./shell/internal_links.js";
import { createFolderSearch, createSearchCommands } from "./shell/folder_search.js";
import { createEditorRuntime } from "./editor/cm/editor_client.js";
import { DocumentProtocolClient } from "./protocol/document_protocol.js";
import { registerCoreMarkdownRenderers } from "./render/core_renderers.js";
import { registerMathRenderer } from "./render/math_renderer.js";
import { registerMindmapRenderer } from "./render/mindmap_renderer.js";
import { registerMermaidRenderer } from "./render/mermaid.js";
import { registerTableRenderer } from "./render/table_renderer.js";
import { TempViewManager } from "./view/temp_view_manager.js";
import { RenderRegistry, exposeRendererExtensionAPI } from "./render/registry.js";
import { FORMAT_COMMANDS, createHistoryMenu, installShellShortcuts, installNativeHistoryBridge } from "./shell/format_commands.js";
import { insertRecordTimestamp, openDocumentTasks } from "./shell/record_tools.js";
import { createDailyWorkbenchPlugin } from "./plugins/daily_workbench_plugin.js";
import { setupNoteCapsule } from "./daily/note_capsule.js";
import { createImageAssetPlugin } from "./plugins/image_assets.js";
import { createWordImportPlugin } from "./plugins/word_import.js";
import { createExportService, createMarkdownPrinter } from "./shell/markdown_printer.js";
import { createOfficialPreview } from "./plugins/official_document/preview.js";
import { createAIDialog, createAISettingsDialog } from "./shell/ai_dialog.js";
import { createSettingsDialog } from "./shell/settings_dialog.js";
import { createOutlinePanel } from "./shell/outline_panel.js";
import { createPluginPanels } from "./plugins/knowledge_library_panel.js";
import { createWorkspaceFilesPanel, pathWithin } from "./shell/workspace_files_panel.js";
import { createPaneResizer, applyDocumentLayout } from "./shell/pane_resizer.js";
import { getActiveMenuPopup, closeMenuPopup, showMenuPopup } from "./shell/menu_popup.js";

const status = document.querySelector("#status");
const revision = document.querySelector("#revision");
const dirty = document.querySelector("#dirty");
const parent = document.querySelector("#editor");
const editorWorkspace = document.querySelector("#editor-workspace");
const fileName = document.querySelector("#file-name");
const diskState = document.querySelector("#disk-state");
const documentStats = document.querySelector("#document-stats");
const sidebarToggleButton = document.querySelector("#toggle-sidebar-btn");
installUIIcons();
const documentTabList = document.querySelector(".document-tab-list");
const newTabButton = document.querySelector("#new-tab-button");
const BUILD_LABEL = "2.4.6 — Stable Workbench Consolidation";
let dailyWorkbenchHandle = null;
const openWorkbenchTabs = new Set();
let activeWorkbenchTab = null;
let reportExternalSyncState = () => {};

function setStatus(text) { status.textContent = text; }

// Daily is a launch surface, never a document tab. Successful document navigation
// dismisses it through the panel-owned state transition so a pending settings
// refresh cannot re-open the overlay after a new tab has become active.
function dismissDailyWorkbench() {
  const daily = document.querySelector("#daily-workbench");
  if (dailyWorkbenchHandle?.dismiss) {
    dailyWorkbenchHandle.dismiss();
    return;
  }
  if (daily) daily.hidden = true;
}

// Daily is a full-area surface over the still-mounted editor. Any document
// navigation (tab click, new tab, tree open) dismisses it so the
// requested document is actually visible without closing the surface first.
function dismissWorkbenchSurfaces() {
  dismissDailyWorkbench();
}


let statsFrame = 0;
let layoutFrame = 0;
function scheduleDocumentStats(editor) {
  if (!documentStats || statsFrame) return;
  statsFrame = requestAnimationFrame(() => {
    statsFrame = 0;
    const metrics = editor?.getDocumentMetrics?.() || { characters: 0, lines: 1 };
    documentStats.textContent = `${metrics.characters} 字符 · ${metrics.lines} 行`;
  });
}

/**
 * Committed-vs-disk state is authoritative: the Source revision comes from the
 * DocumentStore, and "edited but not yet committed" comes from the editor's
 * WorkingJournal. The shell must never invent a revision number of its own.
 */
function syncUncommittedIndicators(editor) {
  const journal = editor?.getJournal?.() || {};
  hasUncommittedEdits = Boolean(journal.pending?.length || journal.inflight?.length);
  if (hasUncommittedEdits) {
    dirty.textContent = "未提交";
    if (diskState) {
      diskState.textContent = "未保存";
      diskState.dataset.dirty = "true";
    }
  }
  renderDocumentTabs();
  reportExternalSyncState();
}

function setDirtyFromJournal(editor) {
  const journal = editor.getJournal();
  if (journal.inflight?.length) dirty.textContent = "提交中…";
  else if (journal.pending?.length) dirty.textContent = "未提交";
  else if (journal.interactions?.length) dirty.textContent = "交互处理中…";
  else dirty.textContent = "已确认";
  reportExternalSyncState();
}

let currentSnapshot = null;
let openDocuments = [];
let activeDocumentId = null;
let hasUncommittedEdits = false;
let workspaceFiles = null;
let workspaceMutationBusy = false;
let documentSaveInProgress = false;
const tabActions = { activate: null, close: null, closeOthers: null };

function cacheDocumentSnapshot(snapshot) {
  if (!snapshot?.documentId) return;
  const { text, ...identity } = snapshot;
  const index = openDocuments.findIndex(item => item.documentId === snapshot.documentId);
  if (index >= 0) openDocuments[index] = { ...openDocuments[index], ...identity };
  else openDocuments.push(identity);
}

function syncWorkbenchVisibility() {
  const daily = document.querySelector("#daily-workbench");
  if (daily) daily.hidden = activeWorkbenchTab !== "daily";
  if (editorWorkspace) editorWorkspace.hidden = Boolean(activeWorkbenchTab);
  document.body.classList.toggle("workbench-tab-active", Boolean(activeWorkbenchTab));
  renderDocumentTabs();
}

function setWorkbenchSurface(type, visible) {
  if (visible) {
    openWorkbenchTabs.add(type);
    activeWorkbenchTab = type;
  } else if (activeWorkbenchTab === type) {
    activeWorkbenchTab = null;
  }
  syncWorkbenchVisibility();
}

function closeWorkbenchTab(type) {
  const wasActive = activeWorkbenchTab === type;
  openWorkbenchTabs.delete(type);
  if (type === "daily") dailyWorkbenchHandle?.dismiss?.();
  if (wasActive) activeWorkbenchTab = null;
  if (wasActive) {
    const fallback = [...openWorkbenchTabs].at(-1);
    if (fallback) {
      if (fallback === "daily") dailyWorkbenchHandle?.open?.();
      activeWorkbenchTab = fallback;
    }
  }
  syncWorkbenchVisibility();
}

function activateWorkbenchTab(type) {
  if (!openWorkbenchTabs.has(type)) return;
  if (type === "daily") dailyWorkbenchHandle?.open?.();
  setWorkbenchSurface(type, true);
}

function renderDocumentTabs() {
  workspaceFiles?.syncActive();
  if (!documentTabList) return;
  const currentWorkbenchTab = typeof activeWorkbenchTab !== "undefined" ? activeWorkbenchTab : null;
  const renderIcon = name => typeof iconMarkup === "function" ? iconMarkup(name) : "";
  documentTabList.replaceChildren();
  for (const snapshot of openDocuments) {
    const active = !currentWorkbenchTab && snapshot.documentId === activeDocumentId;
    const tab = document.createElement("div");
    tab.className = `document-tab${active ? " active" : ""}`;
    tab.dataset.documentId = snapshot.documentId;
    // Uncommitted work lives in the WorkingJournal, not in a guessed revision
    // number: only the active Source can have pending operations.
    const uncommitted = snapshot.documentId === activeDocumentId && hasUncommittedEdits;
    tab.dataset.dirty = uncommitted || Number(snapshot.revision) !== Number(snapshot.savedRevision) ? "true" : "false";
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", active ? "true" : "false");
    tab.tabIndex = 0;
    tab.addEventListener("keydown", event => {
      if (event.target !== tab) return;
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); void tabActions.activate?.(snapshot.documentId); }
    });
    tab.title = snapshot.path || "未命名.md";

    const dirtyMark = document.createElement("span");
    dirtyMark.className = "document-tab-dirty";
    const name = document.createElement("span");
    name.className = "document-tab-name";
    name.textContent = documentDisplayName(snapshot);
    const close = document.createElement("button");
    close.type = "button";
    close.className = "document-tab-close";
    close.setAttribute("aria-label", `关闭 ${name.textContent}`);
    close.title = `关闭 ${name.textContent}`;
    close.innerHTML = renderIcon("close");
    close.addEventListener("click", event => {
      event.stopPropagation();
      void tabActions.close?.(snapshot.documentId);
    });
    tab.addEventListener("click", () => void tabActions.activate?.(snapshot.documentId));
    tab.addEventListener("contextmenu", event => {
      event.preventDefault();
      event.stopPropagation();
      showMenuPopup(tab, [{
        label: "关闭其他标签页",
        disabled: openDocuments.length < 2,
        action: () => void tabActions.closeOthers?.(snapshot.documentId),
      }], { point: { x: event.clientX, y: event.clientY } });
    });
    const fileIcon = document.createElement("span");
    fileIcon.className = "document-tab-icon"; fileIcon.innerHTML = renderIcon("file");
    tab.append(fileIcon, name, dirtyMark, close);
    documentTabList.appendChild(tab);
  }
  const workbenchTabs = typeof openWorkbenchTabs !== "undefined" ? openWorkbenchTabs : new Set();
  for (const [type, label] of [["daily", "每日工作台"]]) {
    if (!workbenchTabs.has(type)) continue;
    const active = activeWorkbenchTab === type;
    const tab = document.createElement("div");
    tab.className = `document-tab workbench-tab${active ? " active" : ""}`;
    tab.dataset.workbench = type;
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", active ? "true" : "false");
    tab.tabIndex = 0;
    const name = document.createElement("span");
    name.className = "document-tab-name";
    name.textContent = label;
    const close = document.createElement("button");
    close.type = "button";
    close.className = "document-tab-close";
    close.setAttribute("aria-label", `关闭${label}`);
    close.title = `关闭${label}`;
    close.innerHTML = renderIcon("close");
    close.addEventListener("click", event => { event.stopPropagation(); closeWorkbenchTab(type); });
    const pageIcon = document.createElement("span");
    pageIcon.className = "document-tab-icon"; pageIcon.innerHTML = renderIcon("calendar");
    tab.append(pageIcon, name, close);
    tab.addEventListener("click", () => activateWorkbenchTab(type));
    tab.addEventListener("keydown", event => {
      if (event.target === tab && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault(); activateWorkbenchTab(type);
      }
    });
    documentTabList.appendChild(tab);
  }
  const selected = documentTabList.querySelector('.document-tab.active');
  if (selected) {
    const bounds = documentTabList.getBoundingClientRect();
    const tabBounds = selected.getBoundingClientRect();
    if (tabBounds.right > bounds.right) documentTabList.scrollLeft += tabBounds.right - bounds.right;
    else if (tabBounds.left < bounds.left) documentTabList.scrollLeft -= bounds.left - tabBounds.left;
  }
}

// External file sync is owned by runtime/services/file_sync.py.

async function refreshDocumentTabs(protocol) {
  const response = await protocol.listDocuments();
  if (!response?.ok) return false;
  openDocuments = Array.isArray(response.documents) ? response.documents.map(({ text, ...identity }) => identity) : [];
  activeDocumentId = response.activeDocumentId || currentSnapshot?.documentId || null;
  renderDocumentTabs();
  return true;
}

function basename(path) {
  const value = String(path || "未命名.md").replace(/\\/g, "/");
  return value.split("/").pop() || "未命名.md";
}

function documentDisplayName(snapshot) {
  // Daily records use the existing first-line projection, keeping the date path
  // as storage identity. Ordinary documents retain their accepted title rules.
  const path = String(snapshot?.path || '').replace(/\\/g, '/');
  if (/(?:^|\/)(?:templates\/daily\/records|daytaily\/\d{4}-\d{2})\/\d{4}-\d{2}-\d{2}\.md$/i.test(path)) {
    const heading = snapshot?.filenameCandidate || snapshot?.titleCandidate;
    if (heading) return heading;
  }
  return snapshot?.title || (!snapshot?.path && (snapshot?.filenameCandidate || snapshot?.titleCandidate))
    || snapshot?.filename || basename(snapshot?.path);
}

function syncFileState(snapshot = currentSnapshot) {
  if (!snapshot) return;
  currentSnapshot = snapshot;
  activeDocumentId = snapshot.documentId || activeDocumentId;
  cacheDocumentSnapshot(snapshot);
  fileName.textContent = documentDisplayName(snapshot);
  fileName.title = snapshot.path || "未命名文档";
  const welcome = document.querySelector('#welcome-panel');
  if (welcome) welcome.hidden = Boolean(snapshot.path || snapshot.isEmpty === false || snapshot.title);
  // Uncommitted work exists only in the WorkingJournal, so the disk indicator
  // must read it too: between a keystroke and its commit ACK the tab already
  // says dirty and the file label must not claim "已保存" in the same frame.
  const isDirty = Boolean(hasUncommittedEdits) || Number(snapshot.revision) !== Number(snapshot.savedRevision);
  diskState.textContent = isDirty ? "未保存" : "已保存";
  diskState.dataset.dirty = isDirty ? "true" : "false";
  renderDocumentTabs();
  reportExternalSyncState();
}

async function saveDocument(editor, protocol, runtime, { saveAs = false } = {}) {
  if (documentSaveInProgress) return false;
  documentSaveInProgress = true;
  try {
  if (workspaceMutationBusy) { setStatus("请等待文件操作完成"); return false; }
  if (!currentSnapshot) return false;
  await editor.flush();
  const stable = await protocol.snapshot();
  if (!stable?.ok) throw new Error(stable?.error || "snapshot failed");
  currentSnapshot = stable.snapshot;
  // Capture the Source identity before the native round trip. The user may
  // switch tabs while the file dialog/save is in flight, and the save
  // acknowledgement must land on the document that was actually written.
  const savedDocumentId = currentSnapshot.documentId;
  const savedRevision = currentSnapshot.revision;
  const savedSource = currentSnapshot.text;
  if (!runtime.available) {
    setStatus("浏览器模式：磁盘保存需要桌面 Runtime");
    syncFileState();
    return false;
  }
  const method = saveAs || !currentSnapshot.path ? "save_markdown_as" : "save_markdown";
  const result = method === 'save_markdown_as'
    ? await runtime.call(method, currentSnapshot.path ?? null, savedSource, currentSnapshot.title || '')
    : await runtime.call(method, currentSnapshot.path ?? null, savedSource);
  if (!result?.ok) throw new Error(result?.error || "保存失败");
  if (result.cancelled) return false;
  const marked = await protocol.markSaved(savedDocumentId, result.path, savedRevision);
  if (!marked?.ok) throw new Error(marked?.error || "mark saved failed");
  cacheDocumentSnapshot(marked.snapshot);
  if (activeDocumentId === savedDocumentId) syncFileState(marked.snapshot);
  await refreshDocumentTabs(protocol);
  setStatus(`已保存 · ${basename(result.path)}`);
  return true;
  } finally { documentSaveInProgress = false; }
}

async function openDocument(editor, protocol, tempViewManager, runtime, path = null) {
  if (workspaceMutationBusy) { setStatus("请等待文件操作完成"); return false; }
  if (tempViewManager?.isDirty) {
    setStatus("请先提交或取消当前 TempView");
    return false;
  }
  await editor.flush();
  if (!runtime.available) { setStatus("浏览器模式：打开本地文件需要桌面 Runtime"); return false; }
  const result = await runtime.call("open_markdown", path);
  if (!result?.ok) throw new Error(result?.error || "打开失败");
  if (result.cancelled) return false;
  const response = await protocol.openTextNew(result.text, result.path);
  if (!response?.ok) throw new Error(response?.error || "open text failed");
  await editor.loadSnapshot(response.snapshot);
  dismissWorkbenchSurfaces();
  syncFileState(response.snapshot);
  await refreshDocumentTabs(protocol);
  setStatus(`${response.reused ? "已切换" : "已打开"} · ${basename(result.path)}`);
  return true;
}

async function newDocument(editor, protocol, tempViewManager) {
  if (workspaceMutationBusy) { setStatus("请等待文件操作完成"); return false; }
  if (tempViewManager?.isDirty) { setStatus("请先提交或取消当前 TempView"); return false; }
  await editor.flush();
  const response = await protocol.newDocument();
  if (!response?.ok) throw new Error(response?.error || "new document failed");
  await editor.loadSnapshot(response.snapshot);
  dismissWorkbenchSurfaces();
  syncFileState(response.snapshot);
  await refreshDocumentTabs(protocol);
  setStatus("新建文档");
  return true;
}

async function activateDocumentTab(editor, protocol, tempViewManager, documentId) {
  if (workspaceMutationBusy) { setStatus("请等待文件操作完成"); return false; }
  if (!documentId) return false;
  // Daily is a full-area work surface over the still-mounted editor. Clicking
  // the already-active document tab must dismiss it too; do not return early
  // merely because the underlying document identity has not changed.
  if (documentId === activeDocumentId) {
    dismissWorkbenchSurfaces();
    editor.focus?.();
    return true;
  }
  if (tempViewManager?.isDirty) { setStatus("请先提交或取消当前 TempView"); return false; }
  await editor.flush();
  const response = await protocol.activateDocument(documentId);
  if (!response?.ok) throw new Error(response?.error || "activate document failed");
  await editor.loadSnapshot(response.snapshot);
  dismissWorkbenchSurfaces();
  syncFileState(response.snapshot);
  await refreshDocumentTabs(protocol);
  setStatus(`已切换 · ${basename(response.snapshot.path)}`);
  return true;
}

async function closeOtherDocumentTabs(editor, protocol, tempViewManager, keepDocumentId) {
  const targets = openDocuments.filter(item => item.documentId !== keepDocumentId).map(item => item.documentId);
  for (const documentId of targets) {
    // A declined unsaved-close confirmation stops the batch so the user can
    // decide again deliberately; the active tab is never included in targets.
    const closed = await closeDocumentTab(editor, protocol, tempViewManager, documentId);
    if (!closed) return false;
  }
  setStatus(`已关闭其他标签页，保留 ${documentDisplayName(openDocuments.find(item => item.documentId === keepDocumentId) || {})}`);
  return true;
}

async function closeDocumentTab(editor, protocol, tempViewManager, documentId) {
  if (workspaceMutationBusy) { setStatus("请等待文件操作完成"); return false; }
  if (!documentId) return false;
  if (tempViewManager?.isDirty && documentId === activeDocumentId) { setStatus("请先提交或取消当前 TempView"); return false; }
  if (documentId === activeDocumentId) await editor.flush();
  const target = openDocuments.find(item => item.documentId === documentId);
  if (target && Number(target.revision) !== Number(target.savedRevision)) {
    const proceed = window.confirm(`“${basename(target.path)}”尚未保存，关闭将丢失修改。仍要关闭吗？`);
    if (!proceed) return false;
  }
  const wasActive = documentId === activeDocumentId;
  const response = await protocol.closeDocument(documentId);
  if (!response?.ok) throw new Error(response?.error || "close document failed");
  // Announce the close BEFORE the editor loads the replacement Source: a
  // document.ready emitted during that load would otherwise re-persist panel
  // state (AI session, review result, outline folds) under the dead id.
  window.dispatchEvent(new CustomEvent('document.closed', { detail: { documentId } }));
  if (wasActive) {
    await editor.loadSnapshot(response.snapshot);
    syncFileState(response.snapshot);
  }
  await refreshDocumentTabs(protocol);
  setStatus("已关闭文档");
  return true;
}

function runFormatCommand(editor, tempViewManager, name) {
  if (tempViewManager?.isDirty) { setStatus("请先提交或取消当前 TempView"); return false; }
  const command = FORMAT_COMMANDS[name];
  if (!command) return false;
  const applied = command(editor);
  if (applied) setStatus(`格式 · ${name}`);
  return applied;
}

function installMenus({ editor, protocol, tempViewManager, runtime, exports, markdownPrinter, official, checker, ai, aiSettings, settings, imageAssets, wordImport = null, searchCommands, productPanels = new Set(), productServices = null, refreshProducts = async () => {}, updatePluginEnabled = async () => {}, getPluginPanels = () => [], openPluginPanel = () => false }) {
  // Export runs through the transient clipboard-free interface: the shell only
  // decides which format the author wants, and the renderer stays in Python.
  const documentTheme = () => document.body.dataset.theme || "light";

  // Menu chrome is intentionally synchronous.  Plugin status is prefetched and
  // cached so opening Help never waits for a Python/pywebview round trip.
  let cachedManageablePlugins = null;
  let pluginStatusRequest = null;
  const refreshPluginStatusCache = () => {
    if (pluginStatusRequest) return pluginStatusRequest;
    pluginStatusRequest = protocol.pluginStatus()
      .then(response => {
        cachedManageablePlugins = (response.plugins || []).filter(item => item.userToggleable);
        return cachedManageablePlugins;
      })
      .catch(error => {
        setStatus(`读取插件状态失败：${error.message || error}`);
        return cachedManageablePlugins || [];
      })
      .finally(() => { pluginStatusRequest = null; });
    return pluginStatusRequest;
  };
  const pluginsBeingToggled = new Set();

  function runExport(name, ...args) {
    if (productServices && !productServices.has(`export.${name}`)) return;
    const run = exports?.[name];
    if (typeof run !== "function") {
      setStatus("当前版本不支持该导出");
      return;
    }
    void Promise.resolve().then(() => run.apply(exports, args)).catch(error => {
      const message = `导出失败：${error?.message || error}`;
      setStatus(message);
      console.error("[Weavien export]", error);
      globalThis.alert?.(message);
    });
  }

  function runImport(format) {
    setStatus(`正在选择${format === "pdf" ? "PDF" : format === "text" ? "文本/Markdown" : "Word/WPS"}文件…`);
    void wordImport.importToNote(format).catch(error => {
      const message = `导入失败：${error?.message || error}`;
      setStatus(message);
      console.error("[Weavien import]", error);
      // A status-bar-only failure is easy to miss, especially when a native
      // file dialog or converter fails. Show the actual actionable cause.
      globalThis.alert?.(message);
    });
  }

  async function openEditorText(content, failureLabel = "打开文档失败") {
    if (tempViewManager?.isDirty) { setStatus("请先提交或取消当前 TempView"); return false; }
    try {
      await editor.flush();
      const opened = await protocol.openTextNew(String(content ?? ""));
      if (!opened?.ok) throw new Error(opened?.error || failureLabel);
      await editor.loadSnapshot(opened.snapshot);
      syncFileState(opened.snapshot);
      await refreshDocumentTabs(protocol);
      return true;
    } catch (error) {
      setStatus(`${failureLabel}：${error.message || error}`);
      return false;
    }
  }

  async function openApplicationDocument(path, failureLabel = "打开手册失败") {
    try {
      const response = await readApplicationText(runtime, path);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await openEditorText(await response.text(), failureLabel);
    } catch (error) {
      setStatus(`${failureLabel}：${error.message || error}`);
      return false;
    }
  }

  let cachedRecentFiles = [];
  function fileMenu() {
    const recent = cachedRecentFiles;
    const items = [
      { label: "新建文档", shortcut: "Ctrl/Cmd+N", action: () => void newDocument(editor, protocol, tempViewManager).catch(error => setStatus(`新建失败：${error.message || error}`)) },
      { label: "打开…", shortcut: "Ctrl/Cmd+O", action: () => void openDocument(editor, protocol, tempViewManager, runtime).catch(error => setStatus(`打开失败：${error.message || error}`)) },
      { label: "打开文件夹 / 工作空间…", action: () => void workspaceFiles?.choose().catch(error => setStatus(`打开工作空间失败：${error.message || error}`)) },
      { label: "保存", shortcut: "Ctrl/Cmd+S", action: () => void saveDocument(editor, protocol, runtime).catch(error => setStatus(`保存失败：${error.message || error}`)) },
      { label: "另存为…", shortcut: "Ctrl/Cmd+Shift+S", action: () => void saveDocument(editor, protocol, runtime, { saveAs: true }).catch(error => setStatus(`另存为失败：${error.message || error}`)) },

    ];
    // Recent files live only in the File menu; the arrow marks the submenu.
    // Read the list on menu opening so clearing/reopening never leaves stale items.
    const recentItems = Array.isArray(recent) && recent.length
      ? recent.slice(0, 12).map(path => ({
          label: basename(path),
          title: path,
          action: () => void openDocument(editor, protocol, tempViewManager, runtime, path)
            .catch(error => setStatus(`打开失败：${error.message || error}`)),
        }))
      : [{ label: "暂无最近文件", disabled: true }];
    recentItems.push({ separator: true });
    recentItems.push({
      label: "清除最近文件",
      disabled: !Array.isArray(recent) || !recent.length || !runtime.available,
      action: () => void runtime.call("clear_recent_files")
        .then(result => setStatus(result?.ok === false ? `清除失败：${result.error}` : "已清除最近文件"))
        .catch(error => setStatus(`清除失败：${error.message || error}`)),
    });
    items.push({ separator: true }, { label: Array.isArray(recent) && recent.length ? `最近文件 (${recent.length})` : "最近文件", children: recentItems });
    // Saving a document already produces Markdown; export is for other formats.
    // Filter submenu contributions before rendering (the top-level menu filter
    // does not inspect child items).
    const exportItems = [
      { label: "HTML 网页…", capability: "export.html", action: () => runExport("html", documentTheme()) },
      { label: "Word（公文版式）…", capability: "export.docx", action: () => runExport("docx", "", documentTheme(), "official") },
      { label: "Word（普通版式）…", capability: "export.docx", action: () => runExport("docx", "", documentTheme(), "plain") },
      { label: "PDF 文档…", capability: "export.pdf", action: () => runExport("pdf", documentTheme()) },
    ].filter(item => !productServices || productServices.has(item.capability));
    // Keep import beside export. Both use the same Shell submenu renderer.
    const importItems = [
      ...(wordImport?.enabled ? [{ label: "Word / WPS 为笔记…", action: () => runImport("word") }] : []),
      ...(wordImport?.pdfEnabled ? [{ label: "PDF 为笔记…", action: () => runImport("pdf") }] : []),
      ...(wordImport?.textEnabled ? [{ label: "文本 / Markdown 为笔记…", action: () => runImport("text") }] : []),
    ];
    items.push({ separator: true });
    if (importItems.length) items.push({ label: "导入", children: importItems });
    if (exportItems.length) items.push({ label: "导出", children: exportItems });
    items.push(
      { label: "Markdown 预览…", action: () => void openMarkdownPreview({ runtime, editor, title: currentSnapshot?.title || basename(currentSnapshot?.path), path: currentSnapshot?.path, setStatus }) },
      { label: "打印", action: () => void markdownPrinter.print() },
      { separator: true },
      { label: "设置…", action: () => void settings.open() },
    );
    return items;
  }

  // Clipboard and context menus remain native. Source history menu commands
  // use the public Editor contract; temporary views retain their own history.

  const menus = {
    help: () => {
      const manageable = Array.isArray(cachedManageablePlugins) ? cachedManageablePlugins : [];
      // Menu rendering must never start an IPC request.  Plugin status is
      // prefetched once at startup and refreshed after an explicit plugin action.
      const manageItems = manageable.map(plugin => ({
        label: `${plugin.state === 'running' ? '✓ ' : ''}${plugin.name || plugin.id} — ${plugin.userEnabled ? '停用' : '启用'}`,
        title: `${plugin.id} · ${plugin.state}`,
        disabled: pluginsBeingToggled.has(plugin.id),
        action: () => {
          if (pluginsBeingToggled.has(plugin.id)) return;
          const nextEnabled = !plugin.userEnabled;
          pluginsBeingToggled.add(plugin.id);
          void updatePluginEnabled(plugin.id, nextEnabled)
            .catch(error => setStatus(`插件操作失败：${error.message || error}`))
            .finally(async () => {
              cachedManageablePlugins = null;
              await refreshPluginStatusCache();
              pluginsBeingToggled.delete(plugin.id);
            });
        },
      }));
      const availablePanels = getPluginPanels();
      const panelItems = availablePanels.map(panel => ({
        label: `${panel.title}${panel.closed ? '（已关闭）' : ''}`,
        action: () => openPluginPanel(panel.id),
      }));
      const pluginActions = availablePanels.flatMap(panel => (panel.actions || []).map(item => ({
        label: item.title || item.command,
        action: () => void protocol.runProductCommand(item.command)
          .then(result => setStatus(result?.ok ? `${item.title || item.command}已执行` : `插件操作失败：${result?.error || 'unknown'}`))
          .catch(error => setStatus(`插件操作失败：${error.message || error}`)),
      })));
      return [{ label: '插件管理', children: manageItems.length ? manageItems : [
          { label: cachedManageablePlugins ? '暂无可管理的插件' : '插件状态暂不可用', disabled: true },
        ] },
        ...(panelItems.length ? [{ label: '插件面板', children: panelItems }] : []),
        ...pluginActions,
        { separator: true },
        { label: 'AI 提示词与模板…', action: () => void ai.openTemplates() },
        { label: 'Markdown 使用手册', action: () => void openApplicationDocument(
          'docs/MARKDOWN_USER_GUIDE.md', '读取 Markdown 手册失败') },
        { label: 'AI 提示词与写作工作流', action: () => void openApplicationDocument(
          'docs/AI_PROMPT_GUIDE.md', '读取 AI 手册失败') },
        { label: '示例文档', children: [
      ['Markdown示例', '# Markdown 示例\n\n## 写作\n\n**粗体**、*斜体*与列表。\n\n- 第一项\n- 第二项\n\n![示例图片](/public/weavien-image-demo.svg)\n'],
      ['公文示例', '---\ntitle: 关于进一步加强生态环境保护工作的通知\n---\n\n# 一、总体要求\n\n坚持绿色发展。\n\n## （一）指导思想\n\n加强统筹协调。\n\n### 1. 工作目标\n\n落实责任，持续改进。\n'],
      ['Math示例', '# 数学示例\n\n面积：$S=\\pi r^2$\n\n$$\nE=mc^2\n$$\n\n| 项目 | 公式 |\n|---|---|\n| 面积 | $S=\\pi r^2$ |\n'],
      ['Mermaid示例', '# Mermaid 示例\n\n```mermaid\nflowchart TD\n  Source --> Metadata\n  Metadata --> Structure\n  Structure --> Presentation\n```\n'],
    ].map(([label, text]) => ({ label, action: () => void openEditorText(text, '打开示例失败') })) }];
    },
    file: fileMenu,
    edit: () => [...createHistoryMenu(editor, { disabled: tempViewManager?.isOpen === true }), ...searchCommands.menu(),
      { separator: true },
      { label:"复制", shortcut:"Ctrl+C", action:() => document.execCommand("copy") },
      { label:"剪切", shortcut:"Ctrl+X", action:() => document.execCommand("cut") },
      { label:"粘贴", shortcut:"Ctrl+V", action:async () => {
        try {
          if (navigator.clipboard?.readText) {
            const text = await navigator.clipboard.readText();
            if (text) {
              const selection = editor.getSelection();
              editor.applyChanges({ from:selection.from, to:selection.to, insert:text }, { origin:"shell:paste" });
            }
          } else setStatus("当前环境不允许读取剪贴板，请使用 Ctrl+V");
        } catch { setStatus("当前环境不允许读取剪贴板，请使用 Ctrl+V"); }
      } },
      { separator: true },
      { label: "当前文档待办…", action: () => openDocumentTasks(editor) },
    ],
    format: () => {
      const command = (label, command, shortcut) => ({
        label, shortcut,
        action: () => runFormatCommand(editor, tempViewManager, command),
      });
      return [
        command("一级标题  #", "heading1"),
        command("二级标题  ##", "heading2"),
        command("三级标题  ###", "heading3"),
        { separator: true },
        command("粗体  **文本**", "bold", "Ctrl/Cmd+B"),
        command("斜体  *文本*", "italic", "Ctrl/Cmd+I"),
        command("删除线  ~~文本~~", "strike"),
        command("行内代码  `code`", "code"),
        { separator: true },
        command("引用  >", "quote"),
        command("无序列表  -", "list"),
        command("有序列表  1.", "ordered"),
        command("任务列表  - [ ]", "task"),
        { separator: true },
        ...["插入当前日期", "插入当前时间", "插入日期与时间"].map((label, index) => ({
          label, action: () => {
            if (tempViewManager?.isDirty || editor.view?.composing) { setStatus("请先结束输入或临时编辑"); return; }
            if (insertRecordTimestamp(editor, ["date", "time", "datetime"][index])) setStatus(`已${label}`);
          },
        })),
        command("链接  [文本](url)", "link"),
        ...(imageAssets?.enabled ? [{ label: "插入本地图片…", action: () => void imageAssets.importFromFile() }] : []),
        command("图片引用  ![alt](url)", "image"),
        command("代码块  ```", "codeblock"),
        command("分割线  ---", "rule"),
      ];
    },
    official: () => productPanels.has("official.tools") ? [
      { label: "公文分页预览", action: () => official.toggle() },
      { label: "稿件审核…", action: () => void checker.open().catch(error => setStatus(`校核失败：${error.message || error}`)) },
    ] : [],
  };

  // Once a top-level menu is open, hovering another heading should switch
  // immediately (desktop-menu behavior). Keep normal click-to-open when closed.
  function openTopLevelMenu(button) {
    const name = button.dataset.menu;
    const builder = menus[name];
    try {
      const items = builder ? builder() : [];
      if (items && typeof items.then === "function") {
        showMenuPopup(button, [{ label: "正在读取菜单…", disabled: true }]);
        void items.then(resolved => {
          if (getActiveMenuPopup()?.button === button) showMenuPopup(button, resolved || []);
        }).catch(error => {
          if (getActiveMenuPopup()?.button === button) showMenuPopup(button, [{ label: "读取失败，请重试", disabled: true }]);
          setStatus(`读取菜单失败：${error.message || error}`);
        });
      } else {
        showMenuPopup(button, items || []);
      }
    } catch (error) { setStatus(`打开菜单失败：${error.message || error}`); }
  }

  document.querySelectorAll("#app-menu [data-menu]").forEach(button => {
    button.addEventListener("click", event => {
      event.stopPropagation();
      if (getActiveMenuPopup()?.button === button) { closeMenuPopup(); return; }
      openTopLevelMenu(button);
    });
    button.addEventListener("mouseenter", () => {
      const active = getActiveMenuPopup();
      if (active?.button && active.button !== button) openTopLevelMenu(button);
    });
  });
  document.addEventListener("click", event => { if (!getActiveMenuPopup()?.element?.contains(event.target)) closeMenuPopup(); });
  document.addEventListener("keydown", event => { if (event.key === "Escape") closeMenuPopup(); });

  // Warm the synchronous menu caches after wiring.  Failure is non-fatal and
  // is reported in the status bar, never by blocking the menu itself.
  if (runtime.available) {
    void runtime.call("recent_files").then(recent => {
      cachedRecentFiles = Array.isArray(recent) ? recent : [];
    }).catch(error => setStatus(`读取最近文件失败：${error.message || error}`));
    runtime.addEventListener("file:recentChanged", event => {
      const files = event?.detail?.files;
      if (Array.isArray(files)) cachedRecentFiles = files.slice();
    });
  }
  void refreshPluginStatusCache();

  document.addEventListener("contextmenu", event => {
    const target = event.target?.nodeType === 3 ? event.target.parentElement : event.target;
    if (!editor.isEditingTarget(target) || tempViewManager?.isOpen || editor.isComposing()) return;
    event.preventDefault();
    event.stopPropagation();
    const state = editor.getHistoryState();
    showMenuPopup(null, [
      { label:"撤销", shortcut:"Ctrl+Z", disabled:!state.canUndo, action:() => editor.undo() },
      { label:"重做", shortcut:"Ctrl+Y", disabled:!state.canRedo, action:() => editor.redo() },
      { separator:true },
      { label:"复制", shortcut:"Ctrl+C", disabled:!editor.getSelection?.() || editor.getSelection().from === editor.getSelection().to, action:() => document.execCommand("copy") },
      { label:"剪切", shortcut:"Ctrl+X", disabled:!editor.getSelection?.() || editor.getSelection().from === editor.getSelection().to, action:() => document.execCommand("cut") },
      { label:"粘贴", shortcut:"Ctrl+V", action:async () => {
        try {
          const text = await navigator.clipboard.readText();
          if (text) {
            const selection = editor.getSelection();
            editor.applyChanges({ from:selection.from, to:selection.to, insert:text }, { origin:"shell:paste" });
          }
        } catch { setStatus("当前环境不允许读取剪贴板，请使用 Ctrl+V"); }
      } },
    ], { point:{ x:event.clientX, y:event.clientY } });
  }, true);

}

async function bootstrap() {
  setStatus("连接 DocumentStore…");
  const [protocol, runtime] = await Promise.all([
    DocumentProtocolClient.connect(),
    createHostRuntimeClient(),
  ]);
  const registry = new RenderRegistry();
  const initialProducts = await protocol.shellSnapshot();
  if (!initialProducts?.ok) throw new Error("plugin snapshot unavailable");
  const productPanels = new Set(initialProducts.contributions.panels.map(item => item.id));
  const productServices = new Set(initialProducts.contributions.services.map(item => item.id));
  const rendererInstallers = new Map([
    ["markdown.core", registerCoreMarkdownRenderers],
    ["math", registerMathRenderer],
    ["mindmap", registerMindmapRenderer],
    ["mermaid", registerMermaidRenderer],
    ["table", registerTableRenderer],
  ]);
  registry.syncContributions(initialProducts.contributions.renderers, rendererInstallers);
  protocol.rendererAvailable = name => Boolean(registry.get(name));
  exposeRendererExtensionAPI(registry);

  const tempViewManager = new TempViewManager(registry);
  const editor = createEditorRuntime({ parent, protocol, registry, runtime, tempViewManager });
  editor.addEventListener("behavior.ready", event => { const commit = event.detail.behavior?.commit; if (commit) console.debug("[Weavien behavior]", commit); });
  editor.addEventListener("document.ready", event => {
    revision.textContent = `rev ${event.detail.snapshot.revision}`;
    dirty.textContent = "已确认";
    hasUncommittedEdits = false;
    syncFileState(event.detail.snapshot);
    scheduleDocumentStats(editor);
    setStatus(`Editor Kernel ${BUILD_LABEL}`);
  });
  editor.addEventListener("document.change", () => {
    const welcome = document.querySelector('#welcome-panel');
    if (welcome) welcome.hidden = true;
    scheduleDocumentStats(editor);
    syncUncommittedIndicators(editor);
  });
  editor.addEventListener("commit.begin", () => { dirty.textContent = "提交中…"; });
  editor.addEventListener("commit.ack", event => {
    revision.textContent = `rev ${event.detail.ack.revision}`;
    dirty.textContent = "已确认";
    hasUncommittedEdits = false;
    if (currentSnapshot) { currentSnapshot = { ...currentSnapshot, revision: Number(event.detail.ack.revision) }; syncFileState(); }
    void protocol.snapshot().then(response => {
      if (response?.ok && response.snapshot.documentId === activeDocumentId) syncFileState(response.snapshot);
    }).catch(error => setStatus(`文档信息刷新失败：${error.message || error}`));
  });
  editor.addEventListener("journal.squashed", () => {
    // A pending sequence that composes to no net change is cancelled without an
    // ACK, so the uncommitted indicator must be withdrawn here.
    hasUncommittedEdits = false;
    setDirtyFromJournal(editor);
    syncFileState();
  });
  editor.addEventListener("source.revealed", event => { dirty.textContent = "源码编辑"; console.debug("[Weavien source.revealed]", event.detail); });
  editor.addEventListener("interaction.queued", event => { dirty.textContent = "交互排队…"; console.debug("[Weavien interaction.queued]", event.detail); });
  editor.addEventListener("interaction.begin", event => { dirty.textContent = "交互中…"; console.debug("[Weavien interaction.begin]", event.detail); });
  editor.addEventListener("interaction.rejected", event => { const reason = event.detail?.reason || "unknown"; dirty.textContent = `交互拒绝: ${reason}`; console.warn("[Weavien interaction rejected]", event.detail); });
  editor.addEventListener("interaction.applied", event => { dirty.textContent = "交互已应用"; console.debug("[Weavien interaction.applied]", event.detail); });
  editor.addEventListener("interaction.deferred", event => { dirty.textContent = "交互等待确认…"; console.debug("[Weavien interaction.deferred]", event.detail); });
  editor.addEventListener("temp.open", event => { dirty.textContent = "临时编辑"; console.debug("[Weavien temp.open]", event.detail); });
  editor.addEventListener("temp.dispose", event => { setDirtyFromJournal(editor); console.debug("[Weavien temp.dispose]", event.detail); });
  editor.addEventListener("commit.conflict", event => { dirty.textContent = "冲突"; setStatus(`冲突：${event.detail.response?.ack?.reason || "unknown"}`); });
  editor.addEventListener("error", event => { dirty.textContent = "错误"; setStatus(String(event.detail.error || "error")); });
  editor.addEventListener("link.navigate", event => {
    void (async () => {
      const { file, anchor } = event.detail?.target || {};
      if (file) {
        const path = relativeDocumentPath(currentSnapshot?.path, file);
        if (!path) { setStatus("内部链接需要已保存的文档和有效的相对路径"); return; }
        const opened = await openDocument(editor, protocol, tempViewManager, runtime, path);
        if (!opened) return;
      }
      if (anchor) {
        // Presentation updates after navigation; reuse the same heading anchors
        // as the Outline, with no secondary editor scroll or text mutation.
        const pos = anchorPosition(editor, anchor);
        if (pos === null) { setStatus(`未找到内部标题：${anchor}`); return; }
        editor.navigateTo({ anchor: pos });
      } else if (file) editor.navigateTo({ anchor: 0 });
    })().catch(error => setStatus(`内部链接打开失败：${error.message || error}`));
  });


  reportExternalSyncState = () => {
    if (!runtime.available || !currentSnapshot?.documentId) return;
    const dirty = Boolean(hasUncommittedEdits || tempViewManager?.isDirty
      || Number(currentSnapshot.revision) !== Number(currentSnapshot.savedRevision));
    void runtime.call("file_sync_state", currentSnapshot.documentId, dirty, true).catch(() => {});
  };
  for (const eventName of ("document.ready document.change commit.begin commit.ack journal.squashed temp.open temp.dispose").split(" ")) {
    editor.addEventListener(eventName, reportExternalSyncState);
  }
  runtime.addEventListener("file:externalChanged", event => {
    const documentId = event.detail?.documentId;
    if (documentId) void runtime.call("file_sync_apply", documentId).catch(error => setStatus(`外部同步失败：${error.message || error}`));
  });
  runtime.addEventListener("file:externalReloaded", event => {
    const snapshot = event.detail?.snapshot;
    if (!snapshot?.documentId) return;
    void (async () => {
      cacheDocumentSnapshot(snapshot);
      renderDocumentTabs();
      if (snapshot.documentId === activeDocumentId) {
        await editor.loadSnapshot(snapshot);
        syncFileState(snapshot);
        await refreshDocumentTabs(protocol);
      }
      setStatus(`已同步外部修改 · ${basename(snapshot.path)}`);
    })().catch(error => setStatus(`外部同步失败：${error.message || error}`));
  });
  runtime.addEventListener("file:externalConflict", event => {
    setStatus(`检测到外部修改，但当前文档有未保存内容，已保留编辑内容 · ${basename(event.detail?.path)}`);
  });
  runtime.addEventListener("file:externalMissing", event => {
    setStatus(`文件已移除或暂时不可访问 · ${basename(event.detail?.path)}（当前内容已保留）`);
  });
  await editor.start();
  reportExternalSyncState();
  document.querySelector('#welcome-start')?.addEventListener('click', () => {
    document.querySelector('#welcome-panel').hidden = true;
    editor.navigateTo({ anchor: 0 });
  });
  applyDocumentLayout({ workspace: editorWorkspace, editor });

  const exports = createExportService({ runtime, editor, getSnapshot: () => currentSnapshot, setStatus });
  const markdownPrinter = createMarkdownPrinter({ runtime, editor, setStatus, getTitle: () => currentSnapshot?.title || basename(currentSnapshot?.path || "Document.md") });
  const official = createOfficialPreview({ editor, runtime, setStatus, getDocumentTitle: () => {
    // This is only for the official-paper preview. Filename candidates are
    // not document metadata, and Markdown H1 remains a normal body heading.
    if (!currentSnapshot?.text?.trim()) return '';
    return currentSnapshot.title || currentSnapshot.filenameCandidate
      || (currentSnapshot.path ? basename(currentSnapshot.path).replace(/\.(?:md|markdown)$/i, '') : '');
  } });
  // A visible preview describes the active Source. A tab switch emits
  // document.ready and a settled edit emits commit.ack, so the panel must be
  // re-rendered instead of keeping the previous document's pages.
  const refreshOfficialPreview = () => { if (official.visible) official.refresh(); };
  editor.addEventListener("document.ready", refreshOfficialPreview);
  editor.addEventListener("commit.ack", refreshOfficialPreview);
  // The AI dock labels itself from shell metadata only; it never keeps text.
  // Visibility is persisted wherever it is changed (menu, shortcut),
  // so a later settings reload can never close a panel the author just opened.
  const ai = createAIDialog({
    runtime,
    protocol,
    editor,
    setStatus,
    getDocumentLabel: () => currentSnapshot?.title || basename(currentSnapshot?.path),
    onVisibilityChange: visible => {
      if (runtime.available) void runtime.call("settings_set", "appearance.aiPanel", Boolean(visible));
    },
  });
  // Native hosts request visibility; use the same idempotent panel instance
  // as Alt+A and the existing in-page controls without toggling it closed.
  const requestAIOpen = (source, requestId = null, duplicate = false, receivedAt = performance.now()) => {
    const initialVisible = ai.visible;
    const id = String(requestId || `${source}-${crypto.randomUUID?.() || Date.now()}`);
    const report = (outcome, finalVisible) => window.dispatchEvent(new CustomEvent("weavien:host-ai-open-result", {
      detail: { request_id: id, source, initial_visible: initialVisible, final_visible: finalVisible,
        duration_ms: performance.now() - receivedAt, duplicate, outcome },
    }));
    if (duplicate) { report("duplicate_ignored", ai.visible); return; }
    void ai.open().then(() => report(ai.visible ? (initialVisible ? "already_open" : "opened") : "unavailable", ai.visible))
      .catch(error => { setStatus(error.message || String(error)); report("failed", ai.visible); });
  };
  window.addEventListener("weavien:host-ai-open", event => {
    const detail = event.detail || {};
    requestAIOpen(String(detail.source || "native-titlebar"), detail.request_id,
      Boolean(detail.duplicate), Number(detail.received_at) || performance.now());
  });
  window.addEventListener("weavien:host-ai-toggle", () => {
    void ai.toggle().catch(error => setStatus(error.message || String(error)));
  });
  const aiSettings = createAISettingsDialog({ runtime, setStatus });
  document.querySelector('#open-ai-assistant')?.addEventListener('click', () => {
    void ai.toggle().catch(error => setStatus(error.message || String(error)));
  });
  document.querySelector('#ai-model-settings-button')?.addEventListener('click', () => void aiSettings.open());
  const settings = createSettingsDialog({
    runtime,
    editor,
    setStatus,
    // One apply path for AI dock visibility: the persisted setting is the
    // source of truth.
    applyAIPanel: visible => {
      ai.syncToolkitTheme();
      ai.setVisible(visible);
    },
  });
  const wordImport = createWordImportPlugin({
    protocol,
    runtime,
    setStatus,
    openImportedNote: async (parsed) => {
      if (tempViewManager?.isDirty) {
        setStatus('请先提交或取消当前 TempView');
        return false;
      }
      await editor.flush();
      const response = await protocol.openTextNew(String(parsed.markdown || ''), null);
      if (!response?.ok) throw new Error(response?.error || '创建导入笔记失败');
      let snapshot = response.snapshot;
      if (parsed.title) {
        const titled = await protocol.setTitle(snapshot.documentId, parsed.title);
        if (titled?.ok) snapshot = titled.snapshot;
      }
      await editor.loadSnapshot(snapshot);
      syncFileState(snapshot);
      await refreshDocumentTabs(protocol);
    },
  });
  wordImport.setEnabled((initialProducts.contributions.integrations || []).some(item => item.id === 'document.import.word'), 'word');
  wordImport.setEnabled((initialProducts.contributions.integrations || []).some(item => item.id === 'document.import.pdf'), 'pdf');
  wordImport.setEnabled((initialProducts.contributions.integrations || []).some(item => item.id === 'document.import.text'), 'text');
  const imageAssets = createImageAssetPlugin({
    editor, runtime, editorElement: parent, dropElement: editorWorkspace, tempViewManager, setStatus,
    getDocument: () => currentSnapshot?.documentId === activeDocumentId ? currentSnapshot : null,
    ensureSaved: () => saveDocument(editor, protocol, runtime),
  });
  imageAssets.setEnabled((initialProducts.contributions.integrations || []).some(item => item.id === 'image.assets'));
  const outline = createOutlinePanel({ editor, setStatus });
  let refreshPluginContributions = async () => {};
  const updatePluginEnabled = async (pluginId, enabled) => {
    const result = await protocol.setPluginEnabled(pluginId, enabled);
    if (!result?.ok) throw new Error(result?.error || '插件切换失败');
    await refreshPluginContributions();
    setStatus(`${enabled ? '已启用' : '已停用'}插件：${result.plugin?.name || pluginId}`);
  };
  const pluginPanels = createPluginPanels({ protocol, outline,
    disablePlugin: pluginId => updatePluginEnabled(pluginId, false),
    getActiveDocument: () => currentSnapshot?.documentId === activeDocumentId ? currentSnapshot : null,
    openKnowledgeSource: async item => {
      const path = typeof item?.path === 'string' ? item.path : '';
      if (!path) { setStatus('该检索结果没有可打开的本地来源路径'); return false; }
      const opened = await openDocument(editor, protocol, tempViewManager, runtime, path);
      if (!opened) return false;
      const text = editor.getText();
      const snippet = String(item.snippet || item.content || '').trim();
      let from = snippet ? text.indexOf(snippet) : -1;
      if (from < 0 && Number.isInteger(Number(item.charStart))) {
        const candidate = Number(item.charStart);
        const prefix = snippet.slice(0, Math.min(48, snippet.length));
        if (candidate >= 0 && prefix && text.slice(candidate, candidate + prefix.length) === prefix) from = candidate;
      }
      if (from >= 0) {
        const to = Math.min(text.length, from + Math.max(1, snippet.length));
        editor.navigateTo({ from, to });
        setStatus(`已打开来源并定位到检索片段 · ${basename(path)}`);
        return true;
      }
      setStatus(`已打开来源文档，但未能精确定位检索片段 · ${basename(path)}`);
      return false;
    },
    setStatus });
  editor.addEventListener('document.ready', pluginPanels.documentChanged);
  editor.addEventListener('commit.ack', pluginPanels.documentChanged);
  // The left dock is resizable chrome: the workspace keeps owning its own
  // internal geometry (applyDocumentLayout re-runs on the editor's own resize).
  const sidebarResizer = createPaneResizer({
    target: document.querySelector("#sidebar"),
    side: "right",
    cssVariable: "--wv-sidebar-width",
    cssVariableHost: document.querySelector("#app-main"),
    defaultWidth: 276,
    min: 176,
    max: 640,
    maxRatio: 0.42,
    settingsPath: "appearance.sidebarWidth",
    runtime,
    // Dragging is a browser/CM resize; re-declaring the document layout is
    // coalesced to one call per frame instead of one per pointermove.
    onWidth: () => {
      if (layoutFrame) return;
      layoutFrame = requestAnimationFrame(() => {
        layoutFrame = 0;
        if (editorWorkspace) applyDocumentLayout({ workspace: editorWorkspace, editor });
      });
    },
  });
  void sidebarResizer?.restore();
  const checker = ai.checker;
  ai.setEnabled(productPanels.has('ai.assistant'));
  ai.setReviewEnabled(productPanels.has('official.tools'));
  workspaceFiles = createWorkspaceFilesPanel({
    beforeMutation: async (operation, path) => {
      if (workspaceMutationBusy || documentSaveInProgress) { setStatus("请等待保存或文件操作完成"); return false; }
      if (tempViewManager?.isDirty) { setStatus("请先提交或取消当前临时编辑"); return false; }
      workspaceMutationBusy = true;
      await editor.flush();
      await refreshDocumentTabs(protocol);
      if (operation === "trash" && openDocuments.some(item => pathWithin(item.path, path))) {
        setStatus("该文件或目录内有打开的文档，请先保存并关闭相关标签页后再移入回收站");
        return false;
      }
      return true;
    },
    afterMutation: async (operation, result) => {
      if (operation === "rename" || operation === "move") {
        const changed = await protocol.relocatePaths(result.oldPath, result.path);
        if (!changed?.ok) throw new Error(`磁盘操作已完成，文档路径更新失败：${changed?.error || "未知错误"}`);
        for (const snapshot of changed.documents || []) {
          cacheDocumentSnapshot(snapshot);
          if (snapshot.documentId === activeDocumentId) syncFileState(snapshot);
        }
      }
      await refreshDocumentTabs(protocol);
    },
    mutationFinished: () => { workspaceMutationBusy = false; },
    // Prefer the live snapshot over the tab cache when updating the file
    // panel: saves/commit ACKs may update it before the tab list refreshes.
    getActiveDocument: () => (currentSnapshot?.documentId === activeDocumentId ? currentSnapshot : null)
      || openDocuments.find(item => item.documentId === activeDocumentId) || null,
    isUncommitted: () => hasUncommittedEdits,
    runtime,
    setStatus,
    openPath: path => openDocument(editor, protocol, tempViewManager, runtime, path),
    openImportPath: path => wordImport.importPathToNote(path),
  });
  installDailyEditorRequests({ runtime, setStatus,
    openDocument: path => openDocument(editor, protocol, tempViewManager, runtime, path),
  });
  sidebarToggleButton?.addEventListener("click", () => outline.toggle());
  tabActions.activate = id => activateDocumentTab(editor, protocol, tempViewManager, id).catch(error => setStatus(`切换失败：${error.message || error}`));
  tabActions.close = id => closeDocumentTab(editor, protocol, tempViewManager, id).catch(error => setStatus(`关闭失败：${error.message || error}`));
  tabActions.closeOthers = id => closeOtherDocumentTabs(editor, protocol, tempViewManager, id).catch(error => setStatus(`关闭其他标签页失败：${error.message || error}`));
  newTabButton?.addEventListener("click", () => void newDocument(editor, protocol, tempViewManager).catch(error => setStatus(`新建失败：${error.message || error}`)));
  void workspaceFiles.refresh();
  await refreshDocumentTabs(protocol);
  dailyWorkbenchHandle = createDailyWorkbenchPlugin({
    root: document.querySelector('#daily-workbench'),
    launchButton: document.querySelector('#open-daily-workbench'),
    document,
    runtime,
    protocol,
    editor,
    askAI: prompt => ai.prefillQuestion(prompt),
    openDocument: path => openDocument(editor, protocol, tempViewManager, runtime, path),
    onStatus: setStatus,
    onSurfaceChange: visible => setWorkbenchSurface("daily", visible),
  });

  setupNoteCapsule({ runtime, document, onStatus: setStatus, onWorkspaceChanged: () => workspaceFiles.refresh() });
  void installWindowChrome({ runtime, setStatus, hasUnsavedChanges: () =>
    Boolean(hasUncommittedEdits || tempViewManager?.isDirty ||
      openDocuments.some(item => Number(item.revision) !== Number(item.savedRevision)))
  }).catch(error => console.error("[Weavien window chrome]", error));
  installShellShortcuts({
    editor, protocol, tempViewManager, runtime, ai,
    newDocument, openDocument, saveDocument, runFormatCommand, setDirtyFromJournal,
    setStatus, setDirty: text => { dirty.textContent = text; },
    getOpenDocuments: () => openDocuments,
  });
  installNativeHistoryBridge({ editor, tempViewManager, getDocumentId: () => currentSnapshot?.documentId });
  const folderSearch = createFolderSearch({ runtime, editor, setStatus,
    openPath: path => openDocument(editor, protocol, tempViewManager, runtime, path),
    getActiveDocument: () => currentSnapshot,
  });
  const searchCommands = createSearchCommands({ editor, tempViewManager, folderSearch, setStatus });
  window.addEventListener("keydown", searchCommands.keydown, true);
  let rendererRefreshPending = false;
  const applyProducts = async contributions => {
    dailyWorkbenchHandle.sync(contributions.panels || []);
    pluginPanels.sync(contributions.panels || [], contributions.commands || []);
    imageAssets.setEnabled((contributions.integrations || []).some(item => item.id === "image.assets"));
    wordImport.setEnabled((contributions.integrations || []).some(item => item.id === "document.import.word"), 'word');
    wordImport.setEnabled((contributions.integrations || []).some(item => item.id === "document.import.pdf"), 'pdf');
    wordImport.setEnabled((contributions.integrations || []).some(item => item.id === "document.import.text"), 'text');
    const renderersChanged = registry.syncContributions(contributions.renderers, rendererInstallers);
    rendererRefreshPending ||= renderersChanged;
    for (const [set, kind] of [[productPanels, 'panels'], [productServices, 'services']]) {
      set.clear();
      for (const item of contributions[kind]) set.add(item.id);
    }
    ai.setEnabled(productPanels.has('ai.assistant'));
    ai.setReviewEnabled(productPanels.has('official.tools'));
    if (!productPanels.has('official.tools')) official.close();
    const officialButton = document.querySelector('#app-menu [data-menu="official"]');
    if (officialButton) officialButton.hidden = !productPanels.has('official.tools');
    closeMenuPopup();
    if (rendererRefreshPending) {
      await editor.refreshPresentation();
      rendererRefreshPending = false;
    }
  };
  await applyProducts(initialProducts.contributions);
  const stopProducts = protocol.watchContributions(applyProducts, {
    onError: error => setStatus(`插件同步失败：${error.message || error}`),
  });
  refreshPluginContributions = stopProducts.refresh;
  // Foreground transitions get immediate fresh contributions; idle tabs fall
  // back to the low-frequency watcher. Both paths share one in-flight request.
  const refreshWhenFocused = () => { void stopProducts.refresh(); };
  const refreshWhenVisible = () => {
    if (document.visibilityState === 'visible') refreshWhenFocused();
  };
  window.addEventListener('focus', refreshWhenFocused);
  document.addEventListener('visibilitychange', refreshWhenVisible);
  window.addEventListener('pagehide', () => {
    window.removeEventListener('focus', refreshWhenFocused);
    document.removeEventListener('visibilitychange', refreshWhenVisible);
    stopProducts();
    dailyWorkbenchHandle?.dispose();
    pluginPanels.dispose();
    imageAssets.dispose();
  }, { once: true });
  installMenus({ editor, protocol, tempViewManager, runtime, exports, markdownPrinter, official, checker, ai, aiSettings, settings, imageAssets, wordImport, searchCommands, productPanels, productServices, refreshProducts: stopProducts.refresh, updatePluginEnabled,
    getPluginPanels: pluginPanels.available, openPluginPanel: pluginPanels.open });

  // The first product snapshot also decides whether the AI dock is enabled.
  // Await the existing deduplicated refresh before releasing queued host opens.
  await stopProducts.refresh();
  // Notify native hosts only after the application command handlers are wired.
  // In particular, queued ai.open commands must not race the AI dock listener.
  window.dispatchEvent(new Event("weavien:frontend-ready"));

}

bootstrap().catch(error => {
  console.error(error);
  setStatus(`启动失败：${error.message || error}`);
});
