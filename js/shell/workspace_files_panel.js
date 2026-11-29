import { showMenuPopup } from "./menu_popup.js";

export function basename(path, fallback = "") { return String(path || fallback).replace(/\\/g, "/").split("/").pop() || fallback; }
export function filePathKey(path) {
  if (!path) return "";
  const value = String(path).replace(/\\/g, "/");
  const windows = /^[A-Za-z]:\//.test(value) || value.startsWith("//");
  const parts = [];
  for (const part of value.split("/")) {
    if (part === "." || !part) continue;
    if (part === ".." && parts.length) parts.pop(); else parts.push(part);
  }
  const key = (value.startsWith("//") ? "//" : value.startsWith("/") ? "/" : "") + parts.join("/");
  return windows ? key.toLowerCase() : key;
}
export function pathWithin(path, parent) {
  const key = filePathKey(path), root = filePathKey(parent).replace(/\/$/, "");
  return Boolean(key && root && (key === root || key.startsWith(root + "/")));
}
export function remapWorkspacePath(path, oldPath, newPath) {
  if (!pathWithin(path, oldPath)) return path;
  const suffix = String(path).replace(/\\/g, "/").slice(String(oldPath).replace(/\\/g, "/").replace(/\/$/, "").length);
  return String(newPath).replace(/[\\/]$/, "") + suffix;
}

export function createWorkspaceFilesPanel({ runtime, openPath, setStatus,
  getActiveDocument = () => null, openImportPath = null, isUncommitted = () => false,
  beforeMutation = async () => true, afterMutation = async () => {}, mutationFinished = () => {} }) {
  const pathEl = document.querySelector("#workspace-folder-path");
  const listEl = document.querySelector("#workspace-file-list");
  const chooseButton = document.querySelector("#workspace-choose-folder");
  const newButton = document.querySelector("#workspace-new-file");
  const leaveButton = document.querySelector("#workspace-leave-folder");
  const sectionLabel = document.querySelector("#file-panel-section-label");
  let root = "", selectedFolder = "", busy = false, generation = 0;
  let expanded = new Set();
  let restoring = true;
  const rememberFolds = () => {
    void runtime.call("settings_set", "files.treeExpanded", { root, paths: [...expanded] }).catch(() => {});
  };
  const fail = error => setStatus?.(`文件操作失败：${error.message || error}`);
  function syncActive() {
    const snapshot = getActiveDocument();
    const dirty = Boolean(snapshot && (isUncommitted() || Number(snapshot.revision) !== Number(snapshot.savedRevision)));
    for (const row of listEl?.querySelectorAll(".workspace-file-item") || []) {
      const active = Boolean(snapshot?.path && filePathKey(snapshot.path) === filePathKey(row.dataset.path));
      row.classList.toggle("active", active);
      row.dataset.dirty = active && dirty ? "true" : "false";
      if (active) row.setAttribute("aria-current", "true"); else row.removeAttribute("aria-current");
    }
  }
  async function children(path, parent, depth, token) {
    const result = await runtime.call("workspace_children", path);
    if (token !== generation) return;
    if (!result?.ok) throw new Error(result?.error || "文件夹读取失败");
    for (const item of result.entries || []) {
      const folder = item.kind === "directory";
      const wrapper = document.createElement("div");
      const row = document.createElement("button");
      row.type = "button";
      row.className = folder ? "workspace-folder-item" : "workspace-file-item";
      row.dataset.path = item.path;
      row.style.paddingLeft = `${8 + depth * 16}px`;
      row.title = item.path;
      const icon = document.createElement("span");
      icon.className = "workspace-tree-icon";
      icon.textContent = folder ? (expanded.has(item.path) ? "▾" : "▸") : (item.importOnly ? "▤" : "·");
      icon.setAttribute("aria-hidden", "true");
      const label = document.createElement("strong"); label.textContent = item.name;
      row.append(icon, label); wrapper.append(row); parent.append(wrapper);
      if (folder) { row.setAttribute("aria-expanded", expanded.has(item.path) ? "true" : "false"); row.classList.toggle("selected", item.path === selectedFolder); }
      row.addEventListener("click", () => {
        if (busy) return;
        if (folder) {
          selectedFolder = item.path;
          if (expanded.has(item.path)) expanded.delete(item.path); else expanded.add(item.path);
          rememberFolds(); void refresh().catch(fail);
        } else {
          selectedFolder = path;
          const action = item.importOnly ? openImportPath : item.editable ? openPath : null;
          if (!action) { setStatus?.("此类型请通过右键菜单在系统文件管理器中显示"); return; }
          void Promise.resolve(action(item.path)).catch(fail);
        }
      });
      row.addEventListener("contextmenu", event => {
        event.preventDefault(); event.stopPropagation();
        selectedFolder = folder ? item.path : path;
        menu(row, event, item);
      });
      row.draggable = true;
      row.addEventListener("dragstart", event => {
        if (busy) { event.preventDefault(); return; }
        event.dataTransfer.setData("application/x-weavien-path", item.path);
        event.dataTransfer.effectAllowed = "move";
      });
      installDrop(row, folder ? item.path : path);
      if (folder && expanded.has(item.path)) {
        const group = document.createElement("div"); wrapper.append(group);
        try { await children(item.path, group, depth + 1, token); }
        catch (error) { const note = document.createElement("div"); note.className = "workspace-file-empty"; note.textContent = error.message; group.append(note); }
      }
    }
  }
  async function refresh() {
    if (busy || !listEl || !pathEl) return;
    const token = ++generation;
    if (!runtime.available) { pathEl.textContent = "需要桌面 Runtime"; return; }
    const snapshot = await runtime.call("workspace_tree_snapshot");
    if (token !== generation) return;
    if (!snapshot?.ok) throw new Error(snapshot?.error || "工作空间读取失败");
    const nextRoot = String(snapshot.workspaceDirectory || "");
    if (nextRoot !== root) { root = nextRoot; selectedFolder = root; expanded = new Set(); }
    if (restoring && root) {
      restoring = false;
      const saved = await runtime.call("settings_get", "files.treeExpanded");
      if (token !== generation) return;
      if (saved?.root === root && Array.isArray(saved.paths)) expanded = new Set(saved.paths.filter(p => pathWithin(p, root)));
    }
    if (sectionLabel) sectionLabel.textContent = "工作空间";
    if (leaveButton) leaveButton.hidden = !root;
    if (chooseButton) chooseButton.hidden = Boolean(root);
    for (const id of ['workspace-new-file','workspace-new-folder','workspace-add-file']) {
      const button = document.querySelector('#'+id);
      if (button) button.disabled = !root;
    }
    pathEl.textContent = root || "尚未选择工作空间"; pathEl.title = root;
    if (newButton) newButton.title = `新建文档 · ${selectedFolder || root}`;
    const fragment = document.createDocumentFragment();
    if (root) await children(root, fragment, 0, token);
    if (token !== generation) return;
    if (!fragment.children.length) {
      const note = document.createElement("div"); note.className = "workspace-file-empty";
      note.textContent = root ? "空文件夹 · 右键新建或添加文件" : "先选择一个文件夹作为工作空间";
      fragment.append(note);
    }
    listEl.replaceChildren(fragment); syncActive();
  }
  async function run(operation, path, value = null) {
    if (busy || !root) return false;
    busy = true;
    try {
      if (!await beforeMutation(operation, path)) return false;
      if (operation === "move" && value == null) {
        const chosen = await runtime.call("workspace_operation", "choose_move_target", path);
        if (!chosen?.ok) throw new Error(chosen?.error || "选择目录失败");
        if (chosen.cancelled) return false;
        value = chosen.path;
      }
      const result = await runtime.call("workspace_operation", operation, path, value);
      if (!result?.ok) throw new Error(result?.error || "操作未完成");
      if (result.cancelled) return false;
      if (operation === "rename" || operation === "move") {
        expanded = new Set([...expanded].map(p => remapWorkspacePath(p, result.oldPath, result.path)));
        selectedFolder = remapWorkspacePath(selectedFolder, result.oldPath, result.path);
      } else if (operation === "trash") {
        expanded = new Set([...expanded].filter(p => !pathWithin(p, path)));
        if (pathWithin(selectedFolder, path)) selectedFolder = root;
      } else if (operation === "create_directory") expanded.add(result.path);
      if (operation.startsWith("create_") || operation === "add_file") expanded.add(path);
      await afterMutation(operation, result);
      rememberFolds();
      if (operation === "create_file") { mutationFinished(); await openPath?.(result.path); }
      setStatus?.(operation === "trash" ? "已移入系统回收站" : operation === "reveal" ? "已在系统文件管理器中显示" : "文件操作完成");
      return true;
    } catch (error) { fail(error); return false; }
    finally { busy = false; mutationFinished(); await refresh().catch(fail); }
  }
  function create(kind = "file", parent = selectedFolder || root) {
    if (busy) return;
    if (!root) { setStatus?.("请先选择工作空间"); return; }
    const name = window.prompt(kind === "directory" ? "新建文件夹" : "新建文档", kind === "directory" ? "新建文件夹" : "新建文档.md");
    if (name == null) return;
    return run(`create_${kind}`, parent, name);
  }
  function menu(anchor, event, item = null) {
    if (busy || !root) return;
    const parent = item?.kind === "directory" ? item.path : selectedFolder || root;
    const entries = [
      { label: "新建文档…", action: () => void create("file", parent) },
      { label: "新建文件夹…", action: () => void create("directory", parent) },
      { label: "添加已有文件（复制）…", action: () => void run("add_file", parent) },
    ];
    if (item) entries.push({ separator: true },
      { label: "重命名…", action: () => { const name = window.prompt("重命名", item.name); if (name != null) void run("rename", item.path, name); } },
      { label: "移动到工作空间内…", action: () => { if (window.confirm("移动后相对图片或文档链接可能需要调整，继续吗？")) void run("move", item.path); } },
      { label: "移入回收站…", action: () => { if (window.confirm(`将“${item.name}”${item.kind === "directory" ? "及其全部内容" : ""}移入系统回收站？`)) void run("trash", item.path); } });
    entries.push({ separator: true }, { label: "在系统文件管理器中显示", action: () => void run("reveal", item?.path || root) },
      { label: "刷新", action: () => void refresh().catch(fail) });
    showMenuPopup(anchor, entries, { point: { x: event.clientX, y: event.clientY } });
  }
  function installDrop(element, parent) {
    element.addEventListener("dragover", event => {
      if (!busy && [...(event.dataTransfer?.types || [])].includes("application/x-weavien-path")) { event.preventDefault(); event.stopPropagation(); event.dataTransfer.dropEffect = "move"; }
    });
    element.addEventListener("drop", event => {
      const path = event.dataTransfer?.getData("application/x-weavien-path");
      if (!path || busy) return;
      event.preventDefault(); event.stopPropagation();
      if (window.confirm("移动后相对图片或文档链接可能需要调整，继续吗？")) void run("move", path, parent || root);
    });
  }
  async function choose() {
    if (busy) return false;
    const result = await runtime.call("choose_working_directory");
    if (!result?.ok) throw new Error(result?.error || "选择失败");
    if (!result.cancelled) { restoring = true; await refresh(); }
    return !result.cancelled;
  }
  listEl?.addEventListener("contextmenu", event => {
    if (event.target.closest?.(".workspace-file-item, .workspace-folder-item")) return;
    event.preventDefault(); selectedFolder = root; menu(listEl, event);
  });
  if (listEl) installDrop(listEl, "");
  chooseButton?.addEventListener("click", () => void choose().catch(fail));
  newButton?.addEventListener("click", () => void create());
  document.querySelector("#workspace-new-folder")?.addEventListener("click", () => void create("directory"));
  document.querySelector("#workspace-add-file")?.addEventListener("click", () => void run("add_file", selectedFolder || root));
  leaveButton?.addEventListener("click", () => {
    if (busy) return;
    void runtime.call("leave_workspace").then(result => {
      if (!result?.ok) throw new Error(result?.error || "退出失败");
      setStatus?.("已移出工作空间 · 磁盘文件和打开文档保持不变"); return refresh();
    }).catch(fail);
  });
  runtime.addEventListener("file:workspaceChanged", () => void refresh().catch(fail));
  document.querySelector('.tab-btn[data-tab="files"]')?.addEventListener("click", () => void refresh().catch(fail));
  return Object.freeze({ refresh: () => refresh().catch(fail), choose, create, syncActive });
}
