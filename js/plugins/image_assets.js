/**
 * Built-in Image Asset Plugin (hosted through Workbench, no CM internals).
 *
 * The HostRuntime owns image-byte I/O; this plugin owns the user gestures and
 * the standard Markdown reference. Source changes only through Editor API.
 * Original clipboard/drag text keeps native behavior.
 */
const MAX_IMAGE_BYTES = 12 * 1024 * 1024;

export function imageMarkdown(reference, label = "图片") {
  if (!/^assets\/image-[a-f0-9]{24}\.(?:png|jpg|gif|webp)$/.test(String(reference || ""))) {
    throw new Error("图片素材引用无效");
  }
  const safeAlt = String(label || "图片").replace(/\s+/g, " ").trim().slice(0, 100)
    .replace(/\\/g, "\\\\").replace(/\[/g, "\\[").replace(/\]/g, "\\]");
  return `![${safeAlt || "图片"}](${reference})`;
}

function imageFileFromTransfer(transfer) {
  if (!transfer) return null;
  for (const item of Array.from(transfer.items || [])) {
    if (item.kind === "file" && /^image\/(?:png|jpeg|gif|webp)$/.test(item.type || "")) {
      return item.getAsFile?.() || null;
    }
  }
  for (const file of Array.from(transfer.files || [])) {
    if (/^image\/(?:png|jpeg|gif|webp)$/.test(file.type || "")) return file;
  }
  return null;
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error || new Error("读取图片失败"));
    reader.onload = () => {
      const data = String(reader.result || "");
      const comma = data.indexOf(",");
      if (comma < 0 || !/^data:image\//i.test(data)) reject(new Error("图片编码无效"));
      else resolve(data.slice(comma + 1));
    };
    reader.readAsDataURL(file);
  });
}

export function createImageAssetPlugin({ editor, runtime, editorElement, dropElement = editorElement, getDocument, ensureSaved, tempViewManager, setStatus }) {
  let enabled = false;
  let busy = false;
  let disposed = false;

  function checkEditingAllowed() {
    if (disposed || !enabled || !runtime.available) throw new Error("当前无法导入图片");
    if (tempViewManager?.isOpen || tempViewManager?.isDirty) throw new Error("请先结束临时编辑，再插入图片");
  }

  function editorIsUnchanged(binding) {
    const current = getDocument();
    const journal = editor.getJournal?.() || {};
    return enabled && !disposed && current?.documentId === binding.documentId
      && current?.path === binding.path
      && Number(current?.revision) === binding.revision
      && editor.documentId === binding.documentId
      && !journal.pending?.length && !journal.inflight?.length;
  }

  async function importImage({ file = null, dropPoint = null } = {}) {
    if (busy) { setStatus("正在插入图片，请稍候"); return false; }
    busy = true;
    try {
      checkEditingAllowed();
      await editor.flush();
      let snapshot = getDocument();
      if (!snapshot?.documentId) throw new Error("没有活动文档");
      // Capture the drop target *before* Save As opens a native dialog.
      // A fresh document can have a welcome overlay, and native dialogs can
      // change focus/selection geometry without changing the intended insert.
      const originalDocumentId = snapshot.documentId;
      const originalSelection = editor.getSelection?.();
      if (!originalSelection) throw new Error("无法取得当前编辑位置");
      const position = dropPoint == null ? null : editor.positionFromPoint?.(dropPoint);
      const selection = Number.isInteger(position)
        ? { from: position, to: position } : originalSelection;
      if (!snapshot.path) {
        const saved = await ensureSaved();
        if (!saved) return false;
        await editor.flush();
        snapshot = getDocument();
      }
      if (!snapshot?.path) throw new Error("请先保存 Markdown 文档");
      if (snapshot.documentId !== originalDocumentId || editor.documentId !== originalDocumentId) {
        throw new Error("保存过程中已切换文档，请在原文档重新插入图片");
      }
      const selectedLabel = editor.getTextRange?.(selection.from, selection.to) || "";
      const binding = { documentId: snapshot.documentId, path: snapshot.path, revision: Number(snapshot.revision) };
      let result;
      if (file) {
        if (!file.size || file.size > MAX_IMAGE_BYTES) throw new Error("图片不能超过 12 MB");
        const base64 = await fileToBase64(file);
        result = await runtime.call("image_asset_import_data", binding.path, base64, file.name || "图片");
      } else {
        result = await runtime.call("image_asset_import_file", binding.path);
      }
      if (result?.cancelled) return false;
      if (!result?.ok) throw new Error(result?.error || "导入图片失败");
      if (!editorIsUnchanged(binding)) throw new Error("文档在导入期间已改变，素材已保存，但没有插入引用，请重新尝试");
      const markdown = imageMarkdown(result.reference, selectedLabel || result.name);
      const from = Math.min(selection.from, selection.to);
      const to = Math.max(selection.from, selection.to);
      // Insert a line break only when necessary, leaving the caret after the
      // image on a separate editing line. The Source remains a normal Markdown
      // transaction through the existing Editor API (never direct CM6 access).
      const sourceText = String(snapshot.text || "");
      const prefix = from > 0 && sourceText[from - 1] !== "\n" ? "\n" : "";
      const suffix = sourceText[to] === "\n" ? "" : "\n";
      const insert = prefix + markdown + suffix;
      editor.applyChanges({ from, to, insert }, { origin: "plugin:image-assets" });
      editor.setSelection({ anchor: from + insert.length });
      setStatus("图片已插入 · " + result.reference);
      return true;
    } catch (error) {
      setStatus(`插入图片失败：${error.message || error}`);
      return false;
    } finally {
      busy = false;
    }
  }

  function onPaste(event) {
    if (!enabled || busy || event.defaultPrevented) return;
    const file = imageFileFromTransfer(event.clipboardData);
    if (!file) return;
    event.preventDefault();
    event.stopPropagation();
    void importImage({ file });
  }

  function onDragOver(event) {
    if (!enabled || busy) return;
    const items = Array.from(event.dataTransfer?.items || []);
    if (items.some(item => item.kind === "file" && /^image\/(?:png|jpeg|gif|webp)$/.test(item.type || ""))) {
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
    }
  }

  function onDrop(event) {
    if (!enabled || busy || event.defaultPrevented) return;
    const file = imageFileFromTransfer(event.dataTransfer);
    if (!file) return;
    event.preventDefault();
    event.stopPropagation();
    const dropPoint = { x: event.clientX, y: event.clientY };
    void importImage({ file, dropPoint });
  }

  editorElement?.addEventListener("paste", onPaste, true);
  // The workspace also contains the empty-document welcome overlay. Binding
  // drag/drop only to the CM host misses gestures on that overlay.
  dropElement?.addEventListener("dragover", onDragOver, true);
  dropElement?.addEventListener("drop", onDrop, true);
  return Object.freeze({
    get enabled() { return enabled; },
    setEnabled(value) { enabled = Boolean(value) && !disposed; },
    importFromFile: () => importImage(),
    dispose() {
      disposed = true;
      enabled = false;
      editorElement?.removeEventListener("paste", onPaste, true);
      dropElement?.removeEventListener("dragover", onDragOver, true);
      dropElement?.removeEventListener("drop", onDrop, true);
    },
  });
}
