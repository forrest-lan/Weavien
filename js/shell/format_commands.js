
function normalizedSelection(editor) {
  const selection = editor.getSelection?.();
  if (!selection) return null;
  const from = Math.min(Number(selection.from), Number(selection.to));
  const to = Math.max(Number(selection.from), Number(selection.to));
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from) return null;
  return { from, to };
}

function applyAndSelect(editor, change, selection, origin) {
  editor.applyChanges(change, { origin });
  if (selection) editor.setSelection(selection);
  return true;
}

/**
 * Format commands read only what they touch.
 *
 * Line structure is a CodeMirror concern, so the shell asks the editor for the
 * line bounds around the selection (`getLineBounds`) and reads the bounded
 * range it will rewrite (`getTextRange`) instead of copying the whole Source.
 */
export function wrapSelection(editor, before, after = before, placeholder = "文本", origin = "shell:format") {
  const range = normalizedSelection(editor);
  if (!range) return false;
  const selected = String(editor.getTextRange?.(range.from, range.to) ?? "");
  const inner = selected || placeholder;
  const insert = `${before}${inner}${after}`;
  const innerFrom = range.from + before.length;
  return applyAndSelect(
    editor,
    { from: range.from, to: range.to, insert },
    { anchor: innerFrom, head: innerFrom + inner.length },
    origin,
  );
}

function selectedLineRange(editor, range) {
  const first = editor.getLineBounds?.(range.from);
  const last = editor.getLineBounds?.(range.to);
  if (!first || !last) return null;
  return { from: Number(first.from) || 0, to: Number(last.to) || 0 };
}

export function prefixSelectedLines(editor, prefix, origin = "shell:format") {
  const range = normalizedSelection(editor);
  if (!range) return false;
  const lines = selectedLineRange(editor, range);
  if (!lines) return false;
  const source = String(editor.getTextRange?.(lines.from, lines.to) ?? "");
  const insert = source.split("\n").map(line => `${prefix}${line}`).join("\n");
  return applyAndSelect(
    editor,
    { from: lines.from, to: lines.to, insert },
    { anchor: lines.from, head: lines.from + insert.length },
    origin,
  );
}

export function insertAtLineBoundary(editor, value, origin = "shell:format") {
  const range = normalizedSelection(editor);
  if (!range) return false;
  const bounds = editor.getLineBounds?.(range.to);
  if (!bounds) return false;
  const at = Number(bounds.to) || 0;
  const length = Number(editor.getDocumentLength?.() ?? at);
  const before = at > 0 ? String(editor.getTextRange?.(at - 1, at) ?? "") : "";
  const after = at < length ? String(editor.getTextRange?.(at, at + 1) ?? "") : "";
  const needsLeadingBreak = at > 0 && before !== "\n";
  const needsTrailingBreak = at < length && after !== "\n";
  const insert = `${needsLeadingBreak ? "\n" : ""}${value}${needsTrailingBreak ? "\n" : ""}`;
  return applyAndSelect(editor, { from: at, to: at, insert }, { anchor: at + insert.length }, origin);
}

export const FORMAT_COMMANDS = Object.freeze({
  heading1: editor => prefixSelectedLines(editor, "# ", "shell:format.heading1"),
  heading3: editor => prefixSelectedLines(editor, "### ", "shell:format.heading3"),
  bold: editor => wrapSelection(editor, "**", "**", "粗体", "shell:format.bold"),
  italic: editor => wrapSelection(editor, "*", "*", "斜体", "shell:format.italic"),
  strike: editor => wrapSelection(editor, "~~", "~~", "删除线", "shell:format.strike"),
  code: editor => wrapSelection(editor, "`", "`", "code", "shell:format.code"),
  heading2: editor => prefixSelectedLines(editor, "## ", "shell:format.heading2"),
  quote: editor => prefixSelectedLines(editor, "> ", "shell:format.quote"),
  list: editor => prefixSelectedLines(editor, "- ", "shell:format.list"),
  ordered: editor => prefixSelectedLines(editor, "1. ", "shell:format.ordered"),
  task: editor => prefixSelectedLines(editor, "- [ ] ", "shell:format.task"),
  link: editor => wrapSelection(editor, "[", "](https://)", "链接文字", "shell:format.link"),
  image: editor => wrapSelection(editor, "![", "](./image.png)", "图片说明", "shell:format.image"),
  codeblock: editor => wrapSelection(editor, "```\n", "\n```", "code", "shell:format.codeblock"),
  rule: editor => insertAtLineBoundary(editor, "---", "shell:format.rule"),
});

/** Source history commands use only the public Editor operation contract. */
export function createHistoryMenu(editor, { disabled = false } = {}) {
  const state = editor?.getHistoryState?.() ?? {};
  return [
    {
      label: "撤销",
      shortcut: "Ctrl+Z",
      disabled: disabled || !state.canUndo || typeof editor?.undo !== "function",
      action: () => disabled ? false : (editor?.undo?.() ?? false),
    },
    {
      label: "重做",
      shortcut: "Ctrl+Y",
      disabled: disabled || !state.canRedo || typeof editor?.redo !== "function",
      action: () => disabled ? false : (editor?.redo?.() ?? false),
    },
  ];
}

/** Workbench-level keyboard shortcuts. Document mutations stay in the editor API. */
export function installShellShortcuts({
  editor, protocol, tempViewManager, runtime, ai,
  newDocument, openDocument, saveDocument, runFormatCommand, setDirtyFromJournal,
  setStatus, setDirty, getOpenDocuments = () => [],
}) {
  window.addEventListener("keydown", event => {
    const mod = event.ctrlKey || event.metaKey;
    const key = event.key.toLowerCase();
    if (event.altKey && !mod && !event.shiftKey && key === "a") {
      if (event.defaultPrevented || event.isComposing || event.keyCode === 229 || editor.isComposing?.()) return;
      event.preventDefault();
      if (!event.repeat && ai) void ai.toggle().catch(error => setStatus?.(error.message || String(error)));
      return;
    }
    if (mod && event.shiftKey && !event.altKey && key === "a") {
      event.preventDefault();
      void ai?.open();
      return;
    }
    if (mod && event.altKey && !event.shiftKey && key === "r") {
      event.preventDefault();
      void ai?.rewrite("polish");
      return;
    }
    const meta = mod && !event.altKey;
    if (!meta) return;
    if (key === "b" || key === "i") {
      event.preventDefault();
      runFormatCommand(editor, tempViewManager, key === "b" ? "bold" : "italic");
      return;
    }
    if (key === "n") {
      event.preventDefault();
      void newDocument(editor, protocol, tempViewManager).catch(error => setStatus(`新建失败：${error.message || error}`));
      return;
    }
    if (key === "o") {
      event.preventDefault();
      void openDocument(editor, protocol, tempViewManager, runtime).catch(error => setStatus(`打开失败：${error.message || error}`));
      return;
    }
    if (key !== "s") return;
    event.preventDefault();
    if (tempViewManager?.isDirty) { setDirty("临时编辑未提交"); setStatus("请先提交或取消当前 TempView"); return; }
    setDirty("提交中…");
    void saveDocument(editor, protocol, runtime, { saveAs: event.shiftKey }).then(() => setDirtyFromJournal(editor)).catch(error => {
      setDirty("错误");
      setStatus(`保存失败：${error.message || error}`);
    });
  });

  window.addEventListener("beforeunload", event => {
    const journal = editor.getJournal();
    const diskDirtyNow = getOpenDocuments().some(item => Number(item.revision) !== Number(item.savedRevision));
    if (!(journal.pending?.length || journal.inflight?.length || tempViewManager?.isDirty || diskDirtyNow)) return;
    event.preventDefault();
    event.returnValue = "";
  });
}

/** A narrow host command port. Native menus remain entirely host-owned. */
export function installNativeHistoryBridge({ editor, tempViewManager, getDocumentId, eventTarget = document, host = globalThis }) {
  let context = null, sequence = 0;
  const invalidate = () => { context = null; };
  const eligible = () => Boolean(context && !context.event.defaultPrevented &&
    context.target?.isConnected && context.documentId === getDocumentId() &&
    !tempViewManager?.isOpen && !editor.isComposing() && editor.isEditingTarget(context.target));
  const capture = event => {
    context = { event, target: event.target, documentId: getDocumentId(), token: ++sequence };
  };
  const port = Object.freeze({
    contextState() {
      if (!eligible()) return null;
      return { token: context.token, documentId: context.documentId, ...editor.getHistoryState() };
    },
    redo(token, documentId) {
      if (!eligible() || token !== context.token || documentId !== context.documentId || !editor.getHistoryState().canRedo) return false;
      return editor.redo();
    },
  });
  host.WeavienNativeHistory = port;
  eventTarget.addEventListener("contextmenu", capture, true);
  eventTarget.addEventListener("compositionstart", invalidate, true);
  editor.addEventListener("document.ready", invalidate);
  editor.addEventListener("document.change", invalidate);
  return () => {
    invalidate();
    eventTarget.removeEventListener("contextmenu", capture, true);
    eventTarget.removeEventListener("compositionstart", invalidate, true);
    editor.removeEventListener("document.ready", invalidate);
    editor.removeEventListener("document.change", invalidate);
    if (host.WeavienNativeHistory === port) delete host.WeavienNativeHistory;
  };
}
