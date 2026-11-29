import { iconMarkup } from "./ui_icons.js";
import { TEMPLATE_EDITOR_MARKUP } from "./template_editor_markup.js";
import { createPaneResizer } from "./pane_resizer.js";
import { createOfficialChecker } from "../plugins/official_document/checker.js";

/** Move only the template shell; document/editor geometry remains CM6-owned. */
export function enableTemplateDragging(manager, handle, viewport = window) {
  if (!manager || !handle) return;
  let x = 0, y = 0, drag = null;
  const interactive = target => Boolean(target?.closest?.('button, input, textarea, select, a, [contenteditable="true"]'));
  const apply = () => {
    manager.style.setProperty('--wv-template-x', `${x}px`);
    manager.style.setProperty('--wv-template-y', `${y}px`);
  };
  const finish = event => {
    if (!drag || (event?.pointerId != null && event.pointerId !== drag.id)) return;
    const id = drag.id;
    drag = null;
    handle.classList.remove('is-dragging');
    if (handle.hasPointerCapture?.(id)) handle.releasePointerCapture(id);
  };
  const reset = () => { finish(); x = 0; y = 0; apply(); };
  handle.title = '拖动标题栏移动 · 双击复位';
  handle.addEventListener('pointerdown', event => {
    if (event.button !== 0 || event.isPrimary === false || interactive(event.target) || drag) return;
    const rect = manager.getBoundingClientRect();
    drag = { id: event.pointerId, startX: event.clientX, startY: event.clientY,
      x, y, left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom };
    handle.setPointerCapture(event.pointerId);
    handle.classList.add('is-dragging');
    event.preventDefault();
  });
  handle.addEventListener('pointermove', event => {
    if (!drag || event.pointerId !== drag.id) return;
    // Inline fallback may extend outside the viewport; leave a title grip reachable.
    const clamp = (value, low, high) => Math.max(low, Math.min(Math.max(low, high), value));
    const dx = clamp(event.clientX - drag.startX, 64 - drag.right, viewport.innerWidth - 64 - drag.left);
    const dy = clamp(event.clientY - drag.startY, 8 - drag.top, viewport.innerHeight - 48 - drag.top);
    x = drag.x + dx; y = drag.y + dy; apply();
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) handle.addEventListener(name, finish);
  handle.addEventListener('dblclick', event => { if (!interactive(event.target)) reset(); });
  viewport.addEventListener('resize', reset);
}

const MODE_TO_TEMPLATE = Object.freeze({
  polish: "official_polish",
  formal: "formal_rewrite",
  concise: "concise",
  expand: "expand",
  proofread: "proofread",
});

const QUICK_TOOLS = [
  ["polish", "✦", "润色", "润色这段文字，保留原意。"],
  ["rewrite", "↗", "改写", "改写这段文字，保留关键信息。"],
  ["continue", "＋", "续写", "从锚点续写，只输出新增正文，避免复述前文。"],
  ["summary", "≡", "总结", "概括要点，保留关键事实。"],
  ["translate", "文", "翻译", "翻译这段文字。优先使用指定语言，未指定时中文译为英文，其他语言译为中文。"],
  ["more", "···", "更多"],
];
const MORE_TOOLS = [
  ["expand", "扩写", "扩写这段内容，保留原意，不虚构事实。"],
  ["shorten", "缩写", "缩短这段内容，保留关键事实。"],
  ["proofread", "纠错", "修正这段文字的错字、语病和标点。"],
  ["tone", "调整语气", "按补充要求调整语气，未指定时采用清晰、自然的语气。"],
  ["key-points", "提取要点", "提取关键要点，使用简短列表。"],
  ["title", "生成标题", "为这段内容生成简洁、贴切的标题。"],
  ["explain", "解释内容", "用易懂的语言解释这段内容。"],
];
const QUICK_PROMPTS = new Map([
  ...QUICK_TOOLS.filter(([, , , prompt]) => prompt).map(([id, , , prompt]) => [id, prompt]),
  ...MORE_TOOLS.map(([id, , prompt]) => [id, prompt]),
]);

export function parseAIContextTokens(input, tokens) {
  if (!tokens.size) return { instruction: input.trim(), items: [] };
  const choices = [...tokens.keys()].sort((a, b) => b.length - a.length)
    .map(name => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
  const pattern = new RegExp(`(?<![\\w@])@(${choices})(?=$|[\\s\\p{P}])`, "gu");
  const items = [];
  const withoutTokens = input.replace(pattern, (_token, name) => {
    items.push(tokens.get(name));
    return " ";
  }).trim();
  const instruction = withoutTokens
    ? input.replace(pattern, (_token, name) => tokens.get(name)?.referenceLabel || " ")
      .replace(/ {2,}/g, " ").replace(/ +(?=[，。；、！？])/g, "").trim()
    : "";
  return { instruction, items };
}

const DEFAULT_TEMPLATE = Object.freeze({
  scope: "auto",
  result_mode: "reference",
  use_nearby: true,
});

/**
 * Capture the current AI target.
 *
 * The shell must not retain a second authoritative copy of the Source. The
 * selection is bounded and therefore kept; the nearby window and the document
 * text are lazy reads that only the payload builder triggers, so a
 * selection-scoped action never copies the whole document.
 */
function boundedContext(editor, override = null) {
  const selection = override || editor.getSelection?.() || { from: 0, to: 0 };
  const from = Math.max(0, Number(selection.from) || 0);
  const to = Math.max(from, Number(selection.to) || from);
  const length = Math.max(to, Number(editor.getDocumentLength?.() ?? to));
  const read = (start, end) => String(editor.getTextRange?.(start, end) ?? "");
  const selected = read(from, to);
  // Neighbouring text exists so the model understands the passage, not so it
  // can rewrite the document: a wide window silently turns a selection task
  // into a full-document task on any short document.
  const nearbyFrom = Math.max(0, from - 800);
  const nearbyTo = Math.min(length, to + 800);
  return {
    ...editor.getDocumentState(),
    revision: Number(editor.getRevision?.() ?? -1),
    length,
    insertRange: { from: editor.getSelection()?.head ?? to, to: editor.getSelection()?.head ?? to },
    range: { from, to },
    selected,
    context: {
      selection: selected,
      get nearby() {
        const before = read(nearbyFrom, from);
        const after = read(to, nearbyTo);
        return from === to
          ? [before && `光标前：\n${before.slice(-680)}`, after && `光标后：\n${after.slice(0, 680)}`].filter(Boolean).join("\n\n")
          : [before, after].filter(Boolean).join("\n\n");
      },
      get document() { return String(editor.getText?.() ?? ""); },
    },
  };
}

/** Clipboard access that also works in the desktop host (no permission prompt). */
async function copyText(text) {
  const value = String(text ?? "");
  if (!value) return false;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch {
    /* fall through to the selection-based path */
  }
  try {
    const area = document.createElement("textarea");
    area.value = value;
    area.setAttribute("readonly", "readonly");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand?.("copy") ?? false;
    area.remove();
    return Boolean(ok);
  } catch {
    return false;
  }
}

export function createAIDialog({ runtime, protocol = null, editor, setStatus, getDocumentLabel = null, onVisibilityChange = null }) {
  let enabled = true;
  // The AI surface is a right-docked shell panel, not a floating window: it is a
  // flex sibling of the editor workspace, so it can never cover the document,
  // and the editor adapter re-resolves its own container geometry when the dock
  // opens, closes or is resized.
  const panel = document.createElement("aside");
  panel.id = "ai-panel";
  panel.className = "ai-panel";
  panel.hidden = true;
  panel.setAttribute("aria-label", "AI 助手");
  panel.innerHTML = `
    <section class="ai-dialog" role="region" aria-label="AI 助手">
      <header class="ai-dialog-head">
        <div><strong>AI 助手</strong><span class="ai-status">就绪</span></div>
        <div class="ai-head-actions"><button type="button" id="ai-model-settings-button" title="本地模型设置" aria-label="本地模型设置">${iconMarkup("settings")}</button><button type="button" data-action="clear">清空</button><button type="button" data-action="close" title="收起面板（Esc）" aria-label="收起 AI 面板">${iconMarkup("right")}</button></div>
      </header>
      <nav class="ai-work-tabs" role="tablist" aria-label="工作视图">
        <button type="button" role="tab" data-work-view="conversation" aria-controls="ai-conversation-view" aria-selected="true">对话</button>
        <button type="button" role="tab" data-work-view="review" aria-controls="ai-review-view" aria-selected="false">审稿</button>
      </nav>
      <div id="ai-conversation-view" class="ai-conversation-view" role="tabpanel">
      <section class="ai-toolkit" aria-label="AI 工具包">
        <div class="ai-toolkit-title">AI 工具包</div>
        <div class="ai-toolkit-grid">
          ${QUICK_TOOLS.map(([action, icon, label]) => `
            <button type="button" data-quick-tool="${action}"${action === "more" ? ' aria-controls="ai-more-tools" aria-expanded="false"' : ""}><span class="ai-toolkit-icon" aria-hidden="true">${icon}</span>${label}</button>
          `).join("")}
        </div>
        <div class="ai-more-tools" id="ai-more-tools" role="group" aria-label="更多写作操作" hidden>
          ${MORE_TOOLS.map(([action, label]) => `<button type="button" data-quick-tool="${action}">${label}</button>`).join("")}
        </div>
      </section>
      <div class="ai-selection-bar">
        <span class="ai-context-doc" title="">文档 —</span>
        <span class="ai-selection-label">当前对象</span>
        <span class="ai-selection-preview">上下文由模板和处理范围决定</span>
        <button type="button" class="ai-recapture" data-action="recapture" title="重新读取当前选区" aria-label="重新读取当前选区">↻</button>
      </div>
      ${TEMPLATE_EDITOR_MARKUP}
      <div class="ai-messages"><div class="ai-message ai-assistant"><div class="ai-message-body">输入问题或 @ 调用文档、资料及模板；AI 修改需确认后应用。</div></div></div>
      <details class="ai-result-actions" hidden><summary>应用结果 · 复制 / 预览替换 / 插入</summary><div class="ai-result-action-buttons">
        <span class="ai-result-label">结果</span>
        <button type="button" data-action="copy">复制</button>
        <button type="button" data-action="replace">替换选区</button>
        <button type="button" data-action="insert">插入光标处</button>
        <span class="ai-insert-at">
          <input class="ai-insert-target" type="text" placeholder="行 / 行:列 / #字符" title="插入位置：第几行、第几行第几列（如 12:3）、或 #字符序号" aria-label="插入位置">
          <button type="button" data-action="insert-at">插入到</button>
        </span>
        <button type="button" data-action="explain" title="让 AI 说明改动理由并对比原文与结果">说明 / 对比</button>
        <span class="ai-result-warning" hidden></span></div>
      </details>
      <div class="ai-compose">
        <div class="ai-compose-box">
          <textarea rows="2" placeholder="直接提问，输入 @ 调用文档、知识库或模板…" aria-label="AI 输入"></textarea>
          <div class="ai-at-menu" role="listbox" aria-label="@ 上下文与模板，按 Tab 选择" hidden></div>
        </div>
        <div class="ai-context-chips" aria-live="polite"></div>
        <div class="ai-targetbar" id="ai-advanced-options" hidden>
          <label>作用于
            <select class="ai-scope-select" aria-label="处理范围">
              <option value="auto">自动</option>
              <option value="selection">选区</option>
              <option value="document">全文</option>
            </select>
          </label>
          <label>资料
            <select class="ai-retrieval-select" aria-label="资料范围">
              <option value="off" selected>关闭（写作优先）</option>
              <option value="notes">笔记</option>
              <option value="knowledge">知识库</option>
              <option value="mixed">笔记+知识库</option>
            </select>
          </label>
          <button type="button" data-action="agent" hidden title="RAG 暂缓发布">深度检索</button>
          <span class="ai-scope-hint"></span>
        </div>
        <div class="ai-sendbar">
          <button type="button" data-action="options" aria-controls="ai-advanced-options" aria-expanded="false">高级选项</button>
          <span title="Ctrl+Enter 发送">Ctrl+↵</span>
          <button type="button" data-action="retry" hidden>重新生成</button>
          <button type="button" data-action="stop" hidden>停止</button>
          <button type="button" data-action="send">发送</button>
        </div>
      </div>
      </div>
      <div id="ai-review-view" class="ai-review-view" role="tabpanel" hidden></div>
    </section>`;
  (document.querySelector("#app-main") || document.body).appendChild(panel);

  // Width is shell chrome read by the layout; the resizer owns only that length.
  const resizer = createPaneResizer({
    target: panel,
    side: "left",
    cssVariable: "--wv-ai-panel-width",
    cssVariableHost: panel.parentElement || document.body,
    defaultWidth: 380,
    min: 280,
    max: 1100,
    maxRatio: 0.72,
    settingsPath: "appearance.aiPanelWidth",
    runtime,
    isEnabled: () => !panel.hidden,
  });
  if (resizer) resizer.element.hidden = panel.hidden;
  void resizer?.restore();

  const messages = panel.querySelector(".ai-messages");
  const status = panel.querySelector(".ai-status");
  const contextDoc = panel.querySelector(".ai-context-doc");
  const preview = panel.querySelector(".ai-selection-preview");
  const input = panel.querySelector(".ai-compose textarea");
  const toolkit = panel.querySelector(".ai-toolkit");
  const moreTools = toolkit.querySelector(".ai-more-tools");
  const moreButton = toolkit.querySelector('[data-quick-tool="more"]');
  const resultActions = panel.querySelector(".ai-result-actions");
  const atMenu = panel.querySelector(".ai-at-menu");
  const chips = panel.querySelector(".ai-context-chips");
  const targetbar = panel.querySelector(".ai-targetbar");
  const optionsButton = panel.querySelector('[data-action="options"]');
  const scopeSelect = panel.querySelector(".ai-scope-select");
  const retrievalSelect = panel.querySelector(".ai-retrieval-select");
  const scopeHint = panel.querySelector(".ai-scope-hint");
  const replaceButton = panel.querySelector('[data-action="replace"]');
  const insertButton = panel.querySelector('[data-action="insert"]');
  const resultWarning = panel.querySelector(".ai-result-warning");
  const insertTargetInput = panel.querySelector(".ai-insert-target");
  const templateManager = panel.querySelector(".ai-template-manager");
  enableTemplateDragging(templateManager, panel.querySelector(".ai-template-manager-head"));
  const templateList = panel.querySelector(".ai-template-list");
  const templateForm = panel.querySelector(".ai-template-form");
  const templateDelete = panel.querySelector('[data-template-action="delete"]');
  const stopButton = panel.querySelector('[data-action="stop"]');
  const retryButton = panel.querySelector('[data-action="retry"]');
  const sendButton = panel.querySelector('[data-action="send"]');
  const agentButton = panel.querySelector('[data-action="agent"]');
  const conversationView = panel.querySelector(".ai-conversation-view");
  const reviewView = panel.querySelector(".ai-review-view");
  let workView = "conversation";
  let templatesLoaded = false;
  function showWorkView(value) {
    workView = value;
    conversationView.hidden = value !== "conversation";
    reviewView.hidden = value !== "review";
    panel.querySelector('[data-work-view="conversation"]').setAttribute("aria-selected", String(value === "conversation"));
    panel.querySelector('[data-work-view="review"]').setAttribute("aria-selected", String(value === "review"));
  }
  function revealPanel() {
    const wasHidden = panel.hidden;
    panel.hidden = false;
    if (resizer) resizer.element.hidden = false;
    if (wasHidden) onVisibilityChange?.(true);
  }
  const checker = createOfficialChecker({ protocol, editor, setStatus, host: reviewView, copyReport: copyText, getDocumentLabel,
    onOpen: () => { showWorkView("review"); revealPanel(); }, onClose: close });
  panel.querySelector('[data-work-view="conversation"]').addEventListener("click", () => {
    void open().catch(error => setStatus?.(error.message));
  });
  panel.querySelector('[data-work-view="review"]').addEventListener("click", () => {
    void checker.open().catch(error => setStatus?.(`校核失败：${error.message || error}`));
  });

  function syncToolkitTheme() {
    const source = document.getElementById("editor-shell");
    if (!source) return;
    const reading = getComputedStyle(source);
    for (const name of ["--wv-doc-text", "--wv-doc-muted", "--wv-doc-border", "--wv-reading-paper"]) {
      toolkit.style.setProperty(name, reading.getPropertyValue(name).trim());
    }
  }

  let current = null;
  let lastResult = "";
  let lastRequest = null;
  let documentReference = false;
  let retrievalFromAt = false;
  let lastOriginal = "";
  let requestId = null;
  let activeStream = null;
  let pendingStream = [];
  let scrollFrame = 0;
  let followOutput = true;
  messages.addEventListener("scroll", () => {
    followOutput = messages.scrollHeight - messages.clientHeight - messages.scrollTop <= 48;
  });
  let templateCache = [];
  let selectedTemplateId = "";
  const sessions = new Map();
  window.addEventListener('document.closed', event => sessions.delete(event.detail.documentId));
  let sessionDocumentId = editor.getDocumentState().documentId;

  function switchDocumentSession() {
    const state = editor.getDocumentState();
    if (state.documentId === sessionDocumentId) {
      if (current && current.revision !== state.revision) current.invalidated = true;
      captureSelection();
      return;
    }
    // Cancel the old Source's stream before selecting the next session.
    const cancelledRequest = requestId;
    if (current) current.invalidated = true;
    if (activeStream) {
      activeStream.stopped = true;
      if (activeStream.id) {
        // Finalise the visible bubble before storing this document's DOM. A
        // later Runtime cancellation event belongs to an inactive document and
        // is intentionally ignored, but the restored session must never remain
        // stuck in a misleading “generating” state.
        handleStreamPayload({ id: activeStream.id, type: 'cancelled' });
      } else {
        const notice = document.createElement('div');
        notice.className = 'ai-message-status';
        notice.setAttribute('role', 'status');
        notice.textContent = '已停止';
        activeStream.node?.appendChild(notice);
        activeStream = null;
        requestId = null;
        pendingStream = [];
        setBusy(false, '已停止');
      }
    } else {
      requestId = null;
      pendingStream = [];
    }
    if (cancelledRequest && runtime.available) void runtime.call('ai_cancel', cancelledRequest).catch(() => {});
    sessions.set(sessionDocumentId, {
      nodes: [...(messages.childNodes || messages.children)], current, lastResult, lastOriginal,
      instruction: input.value, selectedTemplateId, scope: scopeSelect.value,
      documentReference, lastRequest, workView,
    });
    const saved = sessions.get(state.documentId);
    sessionDocumentId = state.documentId;
    messages.replaceChildren(...(saved?.nodes || []));
    current = saved?.current || null;
    if (current && current.revision !== state.revision) current.invalidated = true;
    lastResult = saved?.lastResult || '';
    lastRequest = saved?.lastRequest || null;
    documentReference = saved?.documentReference === true;
    lastOriginal = saved?.lastOriginal || '';
    input.value = saved?.instruction || '';
    selectedTemplateId = saved?.selectedTemplateId || '';
    closeAtMenu();
    scopeSelect.value = saved?.scope || 'auto';
    retrievalSelect.value = 'off';  // Preview 3: no automatic RAG retrieval
    retrievalFromAt = false;
    showWorkView(saved?.workView || 'conversation');
    setBusy(false);
    resultActions.hidden = !lastResult;
    updateResultWarning();
    captureSelection();
    updateTaskUI();
    renderChips();
  }

  function captureSelection() {
    const snap = boundedContext(editor);
    const selected = snap.selected.trim();
    preview.textContent = selected
      ? `已选择 ${selected.length} 个字符`
      : selectedTemplate()?.contextPolicy?.without_selection === "preceding"
        ? "未选择文本，续写将读取光标前文（最多 2400 字符）"
        : scopeSelect.value === "selection" ? "请先选择要处理的文本" : "未选择文本，使用光标附近";
    preview.title = selected ? "AI 将处理选中的文本" : "上下文由当前光标和处理范围决定";
    preview.classList.toggle("has-selection", Boolean(selected));
    // Context metadata is a projection of the shell's current document, never a
    // copy of its text.
    const label = String(getDocumentLabel?.() || "").trim() || "未命名文档";
    contextDoc.textContent = `文档 ${label}`;
    contextDoc.title = label;
    updateScopeHint();
    return snap;
  }

  /**
   * The scope the author picked is authoritative. "自动" is the only value that
   * defers to the current selection; an explicit choice is never silently
   * upgraded to a different target.
   */
  function resolveScope(requested, snap) {
    const scope = String(requested || "auto");
    if (scope === "selection") {
      if (!snap.selected.trim()) throw new Error("当前没有选区：请先在文档中选择要处理的文本");
      return "selection";
    }
    if (scope === "document") return "document";
    return "selection";
  }

  function scopedPayload(snap, resolvedScope) {
    const payload = scopedPayloadValue(snap, resolvedScope);
    // The runtime cannot see the shell's preceding-window clip, so the clip has
    // to travel with the context as an explicit incompleteness flag.
    if (snap.precedingTruncated) payload.precedingTruncated = true;
    return payload;
  }

  function scopedPayloadValue(snap, resolvedScope) {
    if (resolvedScope === "selection") {
      const nearby = snap.documentReference
        ? `当前文档摘录（只作参考）：\n${snap.context.document.slice(0, 900)}\n\n光标或选区附近：\n${snap.context.nearby.slice(0, 400)}`
        : snap.context.nearby;
      return { selection: snap.cursorOnly ? "当前光标（插入锚点，无需改写原文）" : snap.selected, nearby, document: "" };
    }
    return { selection: "", nearby: "", document: snap.context.document };
  }

  function setProposalTarget(snap, resolvedScope, resultMode) {
    current = {
      documentId: snap.documentId, revision: snap.revision, offsetSpace: snap.offsetSpace,
      sourceRevision: snap.revision,
      sourceStable: snap.sourceStable, scope: resolvedScope, targetType: snap.cursorOnly ? "insertion" : resolvedScope,
      insertTargetType: "insertion",
      insertRange: Object.freeze({ ...snap.insertRange }),
      contextComplete: false, documentTruncated: null, resultComplete: false, invalidated: false,
      resultMode,
    };
    if (resolvedScope === "selection") {
      // The selected snippet is bounded, so keeping it as the freshness anchor
      // is cheap and exact.
      current.range = Object.freeze({ ...snap.range });
      current.sourceAtOpen = snap.selected;
    } else {
      // Full-document replacement keeps no copy of the text: the confirmed
      // revision is the authority for whether the target is still valid.
      current.range = Object.freeze({ from: 0, to: snap.length });
      current.sourceAtOpen = null;
    }
    lastOriginal = "";
    replaceButton.textContent = resolvedScope === "document" ? "替换全文" : "替换选区";
    insertButton.textContent = "插入原光标处";
    const targetLabel = `${current.documentId} · revision ${current.revision} · UTF-16`;
    replaceButton.title = `${targetLabel} · [${current.range.from}, ${current.range.to})`;
    insertButton.title = `${targetLabel} · ${current.insertRange.from}`;
    if (!snap.documentId || !snap.sourceStable || !editor.isValidSourceRange(current.range)
      || !editor.isValidSourceRange(current.insertRange)) {
      current.invalidated = true;
      throw new Error("当前目标无效或存在未提交编辑，请等待提交完成后重新生成");
    }
    return current;
  }

  function selectedTemplate() {
    return templateCache.find(item => item.id === selectedTemplateId) || null;
  }

  function updateTaskUI() {
    const template = selectedTemplate();
    input.placeholder = template ? "补充指令（可选）…" : "输入指令，或键入 @ 选择资料、@模板 选择模板…";
    updateScopeHint();
  }

  function retrievalSummary() {
    return {
      off: "关闭",
      notes: "笔记",
      knowledge: "知识库",
      mixed: "笔记+知识库",
    }[retrievalSelect.value] || "关闭";
  }

  function updateScopeHint() {
    const template = selectedTemplate();
    const scope = scopeSelect.value;
    const resultMode = template?.result_mode || "reference";
    const hasSelection = preview.classList.contains("has-selection");
    const scopeText = scope === "selection"
      ? "只处理选区"
      : scope === "document"
        ? "只读取全文"
        : template?.contextPolicy?.without_selection === 'preceding'
          ? '有选区接续选区，无选区读取光标前文'
          : "有选区处理选区，无选区使用光标附近";
    const warn = scope === "selection" && !hasSelection ? " · 当前没有选区" : "";
    const resultText = resultMode === "replace"
      ? "结果可替换原文"
      : resultMode === "insert"
        ? "结果可插入光标处"
        : "结果仅供参考";
    scopeHint.textContent = `${scopeText}${warn} · 资料${retrievalSummary()} · ${resultText}`;
  }

  // @ commands reuse the existing template, scope and retrieval contracts.
  // Never interpret unknown @ words: those are ordinary natural-language input.
  const atBasics = [
    { name: "当前文档", kind: "document-reference", referenceLabel: "当前文档", description: "参考当前文档摘录，保留原操作对象" },
    { name: "当前选区", kind: "scope", value: "selection", description: "只处理选中的文字" },
    { name: "知识库", kind: "retrieval", value: "knowledge", referenceLabel: "知识库", description: "检索相关知识源" },
    { name: "笔记", kind: "retrieval", value: "notes", referenceLabel: "笔记", description: "检索工作空间笔记（含速记）" },
    { name: "全部资料", kind: "retrieval", value: "mixed", referenceLabel: "全部资料", description: "同时检索笔记和知识源" },
    { name: "关闭资料", kind: "retrieval", value: "off", description: "不使用外部资料" },
  ];
  let atItems = [];
  let atActive = 0;
  function atMatch() {
    const before = input.value.slice(0, input.selectionStart);
    const match = /(?:^|[^\w@])@([^@\s]*)$/.exec(before);
    return match ? { from: before.length - match[1].length - 1, to: before.length, term: match[1] } : null;
  }
  function atChoices(term = "") {
    if (!term) return [...atBasics, {name: "模板", kind: "template-picker", description: "浏览或搜索模板"}];
    const templates = templateCache.map(item => ({ name: item.name || item.id, kind: "template", value: item.id, description: item.description || "应用提示词模板" }));
    const actions = [
      { name: "管理模板", kind: "manage", description: "查看、新建、编辑提示词模板" },
      { name: "新建模板", kind: "new", description: "保存自己的提示词模板" },
      { name: "存为模板", kind: "save", description: "把当前指令保存为模板" },
    ];
    const templateSearch = term.startsWith("模板");
    const query = (templateSearch ? term.slice(2) : term).toLowerCase();
    return (templateSearch ? [...templates, ...actions] : [...atBasics, ...templates, ...actions])
      .filter(item => item.name.toLowerCase().includes(query));
  }
  function renderChips() {
    chips.replaceChildren();
    const add = (label, onClick) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ai-context-chip";
      button.textContent = label + " ×";
      button.title = "点击恢复默认";
      button.addEventListener("click", () => { onClick(); updateScopeHint(); renderChips(); });
      chips.appendChild(button);
    };
    if (selectedTemplateId) add(`模板：${selectedTemplate()?.name || selectedTemplateId}`, () => selectTask("", { preserveScope: true }));
    if (documentReference) add("参考：当前文档", () => { documentReference = false; });
    if (scopeSelect.value !== "auto") add(scopeSelect.value === "selection" ? "选区" : "全文", () => { scopeSelect.value = "auto"; });
    if (retrievalSelect.value !== "off") add(`资料：${retrievalSummary()}`, () => {
      retrievalSelect.value = "off";
      retrievalFromAt = false;
    });
  }
  function closeAtMenu() { atMenu.hidden = true; atItems = []; }
  function renderAtMenu() {
    const match = atMatch();
    if (!match) { closeAtMenu(); return; }
    atItems = atChoices(match.term);
    atActive = 0;
    atMenu.replaceChildren();
    if (!atItems.length) { closeAtMenu(); return; }
    atItems.forEach((item, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("role", "option");
      button.className = "ai-at-item";
      button.setAttribute("aria-selected", String(index === atActive));
      const label = document.createElement("strong"); label.textContent = item.name;
      const detail = document.createElement("span"); detail.textContent = item.description;
      button.append(label, detail);
      button.addEventListener("mousedown", event => event.preventDefault());
      button.addEventListener("click", () => void applyAtItem(item));
      atMenu.appendChild(button);
    });
    atMenu.hidden = false;
  }
  async function applyAtItem(item) {
    const match = atMatch();
    if (item.kind === "template-picker" && match) {
      input.setRangeText("@模板", match.from, match.to, "end");
      input.focus();
      renderAtMenu();
      return;
    }
    if (match) {
      const otherText = input.value.slice(0, match.from) + input.value.slice(match.to);
      input.setRangeText(otherText.trim() ? item.referenceLabel || "" : "", match.from, match.to, "end");
      input.value = input.value.replace(/ {2,}/g, " ");
    }
    closeAtMenu();
    applyAtContext(item);
    if (item.kind === "manage" || item.kind === "new") {
      const action = item.kind === "new" ? "new" : "manage";
      if (!await openTemplateEditor({action})) { templateManager.hidden = false; renderTemplateManager(); if (item.kind === "new") fillTemplateForm(); }
    }
    if (item.kind === "save") await saveInstructionAsTemplate();
    updateScopeHint(); renderChips(); input.focus();
  }
  function applyAtContext(item) {
    if (item.kind === "scope") scopeSelect.value = item.value;
    if (item.kind === "document-reference") documentReference = true;
    if (item.kind === "retrieval") {
      const previous = retrievalSelect.value;
      retrievalSelect.value = item.value === "off" || previous === "off" || previous === item.value ? item.value : "mixed";
      retrievalFromAt = true;
    }
    if (item.kind === "template") selectTask(item.value, { preserveScope: true });
  }

  function consumeAtTokens() {
    const tokens = new Map(atBasics.map(item => [item.name, item]));
    tokens.set("选区", tokens.get("当前选区"));
    for (const item of templateCache) {
      const name = item.name || item.id;
      if (!tokens.has(name)) tokens.set(name, { kind: "template", value: item.id });
    }
    const { instruction, items } = parseAIContextTokens(input.value, tokens);
    for (const item of items) applyAtContext(item);
    input.value = instruction;
    closeAtMenu(); updateScopeHint(); renderChips();
  }

  function selectTask(templateId, { preserveScope = false } = {}) {
    selectedTemplateId = String(templateId || "");
    const template = selectedTemplate();
    // A template carries its own default scope, but the author may override it
    // afterwards: the select stays live in every state.
    if (!preserveScope) scopeSelect.value = template?.scope === "selection" ? "selection" : DEFAULT_TEMPLATE.scope;
    // Re-read the target here too: choosing a hint must show immediately which
    // text it will act on, instead of only at send time.
    captureSelection();
    updateTaskUI();
    renderChips();
  }

  function scheduleMessageScroll() {
    if (scrollFrame || !followOutput) return;
    scrollFrame = requestAnimationFrame(() => {
      scrollFrame = 0;
      if (followOutput) messages.scrollTop = messages.scrollHeight;
    });
  }

  function messageBody(node) {
    return node?.querySelector(".ai-message-body") || node;
  }

  async function copyMessage(node, button) {
    const ok = await copyText(messageBody(node)?.textContent || "");
    if (!button) return;
    const label = button.textContent;
    button.textContent = ok ? "已复制" : "复制失败";
    setTimeout(() => { button.textContent = label; }, 1200);
  }

  function addMessage(kind, text = "") {
    const node = document.createElement("div");
    node.className = `ai-message ai-${kind}`;
    const body = document.createElement("div");
    body.className = "ai-message-body";
    body.textContent = text;
    node.appendChild(body);
    if (kind === "assistant") {
      const actions = document.createElement("div");
      actions.className = "ai-message-actions";
      const copy = document.createElement("button");
      copy.type = "button";
      copy.textContent = "复制";
      copy.addEventListener("click", () => void copyMessage(node, copy));
      actions.appendChild(copy);
      node.appendChild(actions);
    }
    messages.appendChild(node);
    scheduleMessageScroll();
    return node;
  }

  function setBusy(value, terminal = "就绪") {
    status.textContent = value ? "生成中…" : terminal;
    stopButton.hidden = !value;
    stopButton.disabled = Boolean(value && activeStream?.stopped);
    sendButton.disabled = value;
    retryButton.hidden = value || !lastRequest;
    agentButton.disabled = value;
  }

  async function openTemplateEditor(seed) {
    const result = await runtime.call("open_template_editor", seed);
    if (result?.unavailable) return false; // Older host/browser: resizable inline fallback.
    if (!result?.ok) {
      status.textContent = result?.error || "无法打开模板窗口";
      return false;
    }
    return true;
  }

  function fillTemplateForm(item = null) {
    templateForm.hidden = false;
    templateForm.elements.template_id.value = item?.id || "";
    templateForm.elements.name.value = item?.name || "";
    templateForm.elements.description.value = item?.description || "";
    templateForm.elements.prompt.value = item?.prompt || "";
    templateForm.elements.scope.value = item?.scope || "auto";
    templateForm.elements.result_mode.value = item?.result_mode || "reference";
    templateForm.elements.without_selection.value = item?.without_selection || "";
    templateForm.elements.use_nearby.checked = item?.use_nearby ?? true;
    templateDelete.hidden = !item || (item.builtin && !item.customized);
    templateDelete.textContent = item?.builtin ? "恢复默认" : "删除";
    templateForm.elements.name.focus();
  }

  function renderTemplateManager() {
    templateList.replaceChildren();
    const custom = templateCache;
    if (!custom.length) {
      const empty = document.createElement("div");
      empty.className = "ai-template-empty";
      empty.textContent = "还没有提示词模板";
      templateList.appendChild(empty);
      return;
    }
    for (const item of custom) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ai-template-list-item";
      const strong = document.createElement("strong");
      const span = document.createElement("span");
      strong.textContent = item.name || item.id;
      span.textContent = `${item.builtin ? (item.customized ? "已自定义 · " : "内置示例 · ") : "我的模板 · "}${item.description || ""}`;
      button.append(strong, span);
      button.addEventListener("click", () => fillTemplateForm(item));
      templateList.appendChild(button);
    }
  }

  async function loadTemplates() {
    const result = await runtime.call("ai_template_list");
    templateCache = Array.isArray(result) ? result : [];
    if (selectedTemplateId && !templateCache.some(item => item.id === selectedTemplateId)) selectedTemplateId = "";
    renderTemplateManager();
    updateTaskUI();
    renderChips();
    if (!atMenu.hidden) renderAtMenu();
  }

  function renderReferences(node, references) {
    if (!node || !Array.isArray(references) || !references.length) return;
    node.querySelector(".ai-references")?.remove();
    const details = document.createElement("details");
    details.className = "ai-references";
    const summary = document.createElement("summary");
    summary.textContent = `引用来源（${references.length}）`;
    details.appendChild(summary);
    const list = document.createElement("div");
    list.className = "ai-reference-list";
    for (const item of references) {
      const row = document.createElement("div");
      row.className = "ai-reference";
      const badge = document.createElement("span");
      badge.className = `ai-reference-badge ${item.sourceKind === "note" ? "is-note" : "is-knowledge"}`;
      badge.textContent = item.sourceKind === "note" ? "笔记" : "知识源";
      const title = document.createElement("strong");
      title.textContent = item.title || "未命名资料";
      const meta = document.createElement("span");
      meta.className = "ai-reference-meta";
      meta.textContent = [item.headingPath, item.path].filter(Boolean).join(" · ");
      const snippet = document.createElement("div");
      snippet.className = "ai-reference-snippet";
      snippet.textContent = item.snippet || "";
      row.append(badge, title, meta, snippet);
      list.appendChild(row);
    }
    details.appendChild(list);
    messageBody(node).insertAdjacentElement("afterend", details);
  }

  function beginStream({ node, proposal, target = null }) {
    const textNode = document.createTextNode("");
    messageBody(node).replaceChildren(textNode);
    pendingStream = [];
    activeStream = { id: null, node, textNode, text: "", proposal: Boolean(proposal),
      target, stopped: false, references: [] };
    return activeStream;
  }

  function handleStreamPayload(payload, { bufferedBeforeStop = false } = {}) {
    const stream = activeStream;
    if (!stream || !stream.id || payload.id !== stream.id) return;
    function finish(kind, text = stream.text, error = "") {
      stream.text = text;
      if (Array.isArray(payload.citations) && payload.citations.length) {
        stream.references = payload.citations;
      }
      if (stream.textNode && stream.textNode.data !== text) stream.textNode.data = text;
      requestId = null;
      activeStream = null;
      pendingStream = [];
      const label = kind === "cancelled" ? "已停止" : kind === "error" ? `AI 错误：${error}`
        : payload.complete === true ? "已完成" : "输出未完整完成";
      setBusy(false, label);
      if (stream.node) {
        const notice = document.createElement("div");
        notice.className = "ai-message-status";
        notice.setAttribute("role", "status");
        notice.textContent = label;
        stream.node.appendChild(notice);
      }
      if (stream.proposal) {
        if (stream.target) stream.target.resultComplete = kind === "done" && payload.complete === true && !stream.stopped;
        lastResult = text;
        resultActions.hidden = !lastResult;
        updateResultWarning();
      }
      renderReferences(stream.node, stream.references);
      scheduleMessageScroll();
    }
    if (payload.type === "delta") {
      if (stream.stopped && !bufferedBeforeStop) return;
      const delta = String(payload.text || "");
      stream.text += delta;
      if (stream.textNode && delta) stream.textNode.appendData(delta);
      scheduleMessageScroll();
      return;
    }
    if (payload.type === "done") {
      finish(stream.stopped ? "cancelled" : "done", stream.stopped ? stream.text : String(payload.text || stream.text));
      return;
    }
    if (payload.type === "error") {
      finish("error", stream.text, String(payload.error || "unknown"));
      return;
    }
    if (payload.type === "cancelled") {
      finish("cancelled");
    }
  }

  /**
   * The request id is only known after the bridge answers, but the model may
   * already be streaming. Payloads that arrive in that window are buffered and
   * replayed instead of being dropped.
   */
  function bindStreamId(stream, id) {
    if (activeStream !== stream) return;
    stream.id = id;
    requestId = id;
    if (stream.stopped) {
      for (const payload of pendingStream) {
        if (payload.type === "delta") handleStreamPayload(payload, { bufferedBeforeStop: true });
      }
      pendingStream = [];
      void cancelStream(stream);
      return;
    }
    if (!pendingStream.length) return;
    const buffered = pendingStream;
    pendingStream = [];
    for (const payload of buffered) handleStreamPayload(payload);
  }

  async function cancelStream(stream) {
    if (activeStream !== stream || !stream.id) return;
    try {
      await runtime.call("ai_cancel", stream.id);
      if (activeStream === stream) handleStreamPayload({ id: stream.id, type: "cancelled" });
    } catch (error) {
      if (activeStream === stream) handleStreamPayload({ id: stream.id, type: "error", error: `停止请求失败：${error.message}` });
    }
  }

  function stopStream() {
    const stream = activeStream;
    if (!stream || stream.stopped) return;
    stream.stopped = true;
    if (stream.target) stream.target.resultComplete = false;
    stopButton.disabled = true;
    status.textContent = stream.id ? "正在停止…" : "等待请求 ID 后停止…";
    if (stream.id) void cancelStream(stream);
  }

  async function startTask(task, snap, resolvedScope, replay = null) {
    const readOnlyAgent = task.kind === "agent";
    if (!enabled) return;
    if (!runtime.available) {
      addMessage("assistant", "桌面 Runtime 不可用。");
      return;
    }
    if (activeStream) return;
    let target = null;
    if (!readOnlyAgent) {
      try { target = setProposalTarget(snap, resolvedScope, "reference"); }
      catch (error) { setStatus?.(error.message); return; }
    }
    lastResult = "";
    if (readOnlyAgent) current = null;
    resultActions.hidden = true;
    const node = addMessage("assistant", "");
    const stream = beginStream({ node, proposal: !readOnlyAgent, target });
    setBusy(true);
    let result;
    // An explicit source instruction takes precedence over a stale UI default.
    const question = String(task.prompt || task.instruction || '');
    const explicitKnowledge = /(?:根据|依据|查询|检索|参考|使用).{0,8}(?:知识库|知识源)|(?:知识库|知识源).{0,8}(?:回答|查询|检索)/.test(question);
    const effectiveRetrieval = !retrievalFromAt && explicitKnowledge && retrievalSelect.value === 'notes'
      ? 'knowledge' : retrievalSelect.value; // Preview 3 defaults to off; legacy scope contract retained
    task = replay?.task ?? { ...task, document_title: String(getDocumentLabel?.() || ''),
      documentId: snap.documentId, sourceRevision: snap.revision,
      retrieval: { mode: effectiveRetrieval, limit: 6 } };
    const payload = replay?.payload ?? scopedPayload(snap, resolvedScope);
    if (!readOnlyAgent) lastRequest = { task, payload, snap, resolvedScope };
    try { result = await runtime.call("ai_stream_task", task, payload); }
    catch (error) { result = { ok: false, error: error.message }; }
    if (activeStream !== stream) {
      if (result?.id) void runtime.call("ai_cancel", result.id).catch(() => {});
      return;
    }
    if (!result?.ok) {
      stream.id = result?.id || "request-rejected";
      handleStreamPayload({ id: stream.id, type: "error", error: result?.error || "AI 请求失败" });
      return;
    }
    if (typeof result.id !== "string" || !result.id) {
      stream.id = "request-rejected";
      handleStreamPayload({ id: stream.id, type: "error", error: "AI 请求缺少有效 ID" });
      return;
    }
    const runtimeScope = result.scope || resolvedScope;
    const resultMode = result.resultMode || "reference";
    stream.references = Array.isArray(result.references) ? result.references : [];
    if (target) {
      target.resultMode = snap.insertionOnly ? "insert" : resultMode;
      target.contextComplete = result.contextComplete === true && snap.precedingTruncated !== true;
      target.documentTruncated = result.documentTruncated === false ? false : true;
      if (runtimeScope !== resolvedScope) target.invalidated = true;
    }
    bindStreamId(stream, result.id);
  }

  /** "Explain / compare" streams a second, reference-only answer. */
  async function explainResult() {
    if (!enabled) return;
    if (activeStream) return;
    if (!lastResult) return;
    if (!runtime.available) {
      addMessage("assistant", "桌面 Runtime 不可用。");
      return;
    }
    if (requestId) await runtime.call("ai_cancel", requestId);
    const node = addMessage("assistant", "");
    const stream = beginStream({ node, proposal: false });
    setBusy(true);
    const original = lastOriginal || currentTargetText();
    let result;
    try { result = await runtime.call("ai_stream_task", { kind: "explain", original, revised: lastResult }, { selection: "", nearby: "", document: "" }); }
    catch (error) { result = { ok: false, error: error.message }; }
    if (activeStream !== stream) {
      if (result?.id) void runtime.call("ai_cancel", result.id).catch(() => {});
      return;
    }
    if (!result?.ok) {
      stream.id = result?.id || "request-rejected";
      handleStreamPayload({ id: stream.id, type: "error", error: result?.error || "AI 请求失败" });
      return;
    }
    if (typeof result.id !== "string" || !result.id) {
      stream.id = "request-rejected";
      handleStreamPayload({ id: stream.id, type: "error", error: "AI 请求缺少有效 ID" });
      return;
    }
    bindStreamId(stream, result.id);
  }

  function currentTargetText() {
    if (current?.scope === "selection") {
      return String(editor.getTextRange?.(current.range.from, current.range.to) ?? "");
    }
    return String(editor.getText?.() ?? "");
  }

  /**
   * A self-written instruction is the fastest path to a good result, so a good
   * one must be reusable without learning the template syntax: this seeds the
   * template form from the current instruction, scope and result intent.
   */
  async function saveInstructionAsTemplate() {
    const instruction = input.value.trim();
    if (!instruction) {
      status.textContent = "先写下任务指令，再存为模板";
      input.focus();
      return;
    }
    const scope = scopeSelect.value;
    const target = scope === "document"
      ? "当前文稿：\n{{document}}"
      : scope === "selection"
        ? "目标文本：\n{{selection}}\n\n附近上下文（仅供理解，不要改写）：\n{{nearby}}"
        : "选中文本：\n{{selection}}\n\n当前文档：\n{{document}}";
    const draft = {
      name: instruction.replace(/\s+/g, " ").slice(0, 20),
      description: instruction.replace(/\s+/g, " ").slice(0, 80),
      prompt: `${instruction}\n\n${target}`,
      scope,
      result_mode: scope === "document" ? "insert" : "replace",
      use_nearby: true,
    };
    if (await openTemplateEditor({ action: "new", template: draft })) return;
    fillTemplateForm(draft);
    templateManager.hidden = false;
    status.textContent = "已按当前指令预填模板，确认后保存";
  }

  async function submitAgentQuestion() {
    if (!enabled || activeStream) return;
    const instruction = input.value.trim();
    if (!instruction) { status.textContent = "请先输入问题"; return; }
    const snap = captureSelection();
    if (!snap.documentId || !Number.isInteger(snap.revision) || snap.revision < 0
      || snap.sourceStable !== true) {
      status.textContent = "当前文档尚未同步，请等待提交后重试";
      return;
    }
    addMessage("user", `${instruction}\n· 深度检索（只读工具）`);
    input.value = "";
    await startTask({ kind: "agent", prompt: instruction }, snap, "document");
  }

  async function submitTask({ quickTool = null } = {}) {
    if (!enabled) return;
    if (activeStream) return;
    consumeAtTokens();
    const template = quickTool ? null : selectedTemplate();
    const extra = input.value.trim();
    const instruction = quickTool
      ? [QUICK_PROMPTS.get(quickTool), extra && `补充指令：${extra}`].filter(Boolean).join("\n")
      : extra;
    if (!template && !instruction) return;
    let snap = boundedContext(editor);
    let currentLine = false;
    if ((template || (quickTool && quickTool !== "continue")) && scopeSelect.value === "auto"
      && !snap.selected.trim() && template?.contextPolicy?.without_selection !== "preceding") {
      const line = editor.getLineBounds(snap.insertRange.from);
      let from = Math.max(line.from, snap.insertRange.from - 1200);
      let to = Math.min(line.to, snap.insertRange.from + 1200);
      if (!editor.isValidSourceRange({ from, to: from })) from++;
      if (!editor.isValidSourceRange({ from: to, to })) to--;
      const local = boundedContext(editor, { from, to });
      if (local.selected.trim()) { snap = local; currentLine = true; }
    }
    let preceding = false;
    if (template?.contextPolicy?.without_selection === 'preceding'
      && scopeSelect.value === 'auto' && !snap.selected.trim()) {
      const cursor = snap.insertRange.from;
      // A raw UTF-16 offset can split a surrogate pair (the caret sitting right
      // after an emoji): step the window start back to a real source boundary so
      // a lone surrogate is never sent.
      const atBoundary = offset => {
        if (offset <= 0) return true;
        if (typeof editor.isValidSourceRange === "function") return editor.isValidSourceRange({ from: offset, to: offset });
        const pair = String(editor.getTextRange?.(offset - 1, offset + 1) ?? "");
        const before = pair.charCodeAt(0), after = pair.charCodeAt(1);
        return !(before >= 0xd800 && before <= 0xdbff && after >= 0xdc00 && after <= 0xdfff);
      };
      let from = Math.max(0, cursor - 2400);
      while (from > 0 && !atBoundary(from)) from -= 1;
      snap = boundedContext(editor, { from, to: cursor });
      snap.context = { selection: snap.selected, nearby: '', document: '' };
      preceding = true;
      snap.precedingTruncated = cursor - 2400 > 0;
      if (!snap.selected.trim()) {
        setStatus('光标前没有正文，请先输入内容或明确选择全文');
        return;
      }
    }
    let resolvedScope;
    try { resolvedScope = resolveScope(scopeSelect.value, snap); }
    catch (error) {
      setStatus?.(error.message);
      status.textContent = error.message;
      addMessage("assistant", `${error.message}\n把“作用于”改为“全文”可以直接处理整篇文档。`);
      return;
    }
    snap.cursorOnly = resolvedScope === "selection" && !snap.selected.trim();
    snap.insertionOnly = snap.cursorOnly || quickTool === "continue";
    snap.documentReference = documentReference;
    if (template && documentReference && resolvedScope === "selection"
      && (!(template.use_nearby ?? template.contextPolicy?.include_nearby) || !/\{\{\s*nearby\s*\}\}/.test(template.prompt || ""))) {
      status.textContent = "此模板未使用附近参考资料。请移除模板或当前文档引用。";
      return;
    }
    if (template && retrievalSelect.value !== "off" && template.result_mode !== "reference") {
      status.textContent = "此编辑模板不使用检索资料。请移除模板或关闭资料。";
      return;
    }
    const targetLabel = preceding ? "光标前文" : currentLine ? "当前行" : "选区";
    const targetLength = preceding ? snap.selected.length : snap.selected.trim().length;
    const target = (snap.cursorOnly ? "光标" : resolvedScope === "selection" ? `${targetLabel} ${targetLength} 字` : "全文")
      + (documentReference && resolvedScope === "selection" ? " · 参考当前文档" : "") + ` · 资料${retrievalSummary()}`;

    if (template) {
      const label = `${template.name || template.id} · ${target}`;
      addMessage("user", instruction ? `${label}\n${instruction}` : label);
      input.value = "";
      await startTask({ kind: "template", template_id: template.id, scope: resolvedScope, instruction }, snap, resolvedScope);
      return;
    }

    addMessage("user", `${instruction}\n· ${target}`);
    input.value = "";
    await startTask({ kind: "prompt", prompt: instruction, scope: resolvedScope }, snap, resolvedScope);
  }

  function showMoreTools(visible) {
    moreTools.hidden = !visible;
    moreButton.setAttribute("aria-expanded", String(visible));
  }

  toolkit.addEventListener("click", event => {
    const tool = event.target.closest("[data-quick-tool]");
    const action = tool?.dataset.quickTool;
    if (action === "more") { showMoreTools(moreTools.hidden); return; }
    if (!QUICK_PROMPTS.has(action) || activeStream) return;
    if (moreTools.contains(tool)) moreButton.focus();
    showMoreTools(false);
    void submitTask({ quickTool: action }).catch(error => setStatus?.(error.message || String(error)));
  });

  function retryTask() {
    if (!enabled || activeStream || !lastRequest) return;
    const { task, snap, resolvedScope } = lastRequest;
    const state = editor.getDocumentState();
    if (state.documentId !== snap.documentId || state.revision !== snap.revision || !state.sourceStable) {
      status.textContent = "正文已变化，请使用当前选区或光标重新发送。";
      return;
    }
    void startTask(task, snap, resolvedScope, lastRequest);
  }

  /**
   * A selection task must stay local. When the answer is far larger than the
   * text it was asked to edit it is almost always a document-wide answer, so the
   * author is warned before a replace can swallow the selection.
   */
  function updateResultWarning() {
    if (!resultWarning) return;
    if (current?.invalidated) {
      resultWarning.hidden = false;
      resultWarning.textContent = 'outdated · 正文或编辑目标已变化，请按需重新生成';
      return;
    }
    if (current?.documentTruncated) {
      resultWarning.hidden = false;
      resultWarning.textContent = "本次仅使用了部分文档内容，不能直接替换全文。";
      return;
    }
    if (current?.resultComplete !== true) {
      resultWarning.hidden = false;
      resultWarning.textContent = "生成结果尚未完整完成，不能直接应用。";
      return;
    }
    const targetLength = current?.scope === "selection"
      ? String(current.sourceAtOpen || "").length
      : Number(current?.range ? current.range.to - current.range.from : 0);
    const suspicious = current?.scope === "selection"
      && targetLength > 0
      && lastResult.length > Math.max(600, targetLength * 4);
    resultWarning.hidden = !suspicious;
    resultWarning.textContent = suspicious
      ? `结果 ${lastResult.length} 字，明显长于选区 ${targetLength} 字：已禁止直接替换，请重新生成`
      : "";
  }

  function validateApplication(mode, range = null) {
    if (mode === 'replace' && current?.resultMode === 'insert') {
      setStatus('续写 Proposal 请使用插入，保留已有正文');
      return null;
    }
    const result = editor.validateProposal(current, { mode, range });
    if (!result.ok) {
      setStatus?.(`AI Proposal \u5df2\u62d2\u7edd\uff1a${result.reason}\uff1b\u8bf7\u91cd\u65b0\u751f\u6210`);
      return null;
    }
    return result.range;
  }

  function applyResult(mode) {
    if (!lastResult) return;
    if (current?.scope === "selection" && mode === "replace") {
      const targetLength = String(current.sourceAtOpen || "").length;
      if (targetLength > 0 && lastResult.length > Math.max(600, targetLength * 4)) {
        setStatus?.("AI 输出显著超出选区，已阻止替换；请缩短生成或重新执行任务");
        updateResultWarning();
        return;
      }
    }
    let range = validateApplication(mode, mode === "insert-at" ? current?.insertRange : null);
    if (!range) return;
    if (mode === "insert-at") {
      const offset = parseInsertTarget(insertTargetInput?.value);
      if (offset === null) range = validateApplication("insert");
      else {
        const target = { from: offset, to: offset };
        range = validateApplication("insert-at", target);
      }
    }
    if (!range) return;
    // Explicitly show what will be replaced before changing the author's source.
    // This confirmation is not a second editor: CM6 remains the only transaction owner.
    if (mode === "replace") {
      const originalPreview = String(editor.getTextRange(range.from, range.to));
      const preview = value => {
        const text = String(value).replace(/\\s+/g, " ").trim();
        return text.length > 160 ? `${text.slice(0, 160)}…` : text || "（空）";
      };
      const scopeLabel = current?.scope === "document" ? "全文" : "选区";
      const message = [
        `确认替换${scopeLabel}？`,
        `原文 ${originalPreview.length} 字 → AI 结果 ${lastResult.length} 字`,
        "",
        `原文：${preview(originalPreview)}`,
        "",
        `修改后：${preview(lastResult)}`,
        "",
        "确认后可使用编辑器撤销（Ctrl+Z）。",
      ].join("\\n");
      if (!window.confirm(message)) return;
      // The author may have switched documents or edited text while the
      // confirmation was visible; never apply an unvalidated stale proposal.
      range = validateApplication("replace");
      if (!range) return;
    } else {
      const excerpt = lastResult.length > 160 ? `${lastResult.slice(0, 160)}…` : lastResult;
      if (!window.confirm(`确认在第 ${range.from + 1} 个字符位置插入 ${lastResult.length} 字？\n\n${excerpt}\n\n确认后可撤销（Ctrl+Z）。`)) return;
      range = validateApplication(mode, range);
      if (!range) return;
    }
    const original = String(editor.getTextRange(range.from, range.to));
    editor.applyChanges({ from: range.from, to: range.to, insert: lastResult }, { origin: "ai.proposal" });
    lastOriginal = original;
    // A confirmed proposal is consumed once; further applications require a new task.
    current.invalidated = true;
    if (mode === "replace") {
      editor.setSelection({ anchor: range.from, head: range.from + lastResult.length });
      captureSelection();
    } else editor.setSelection({ anchor: range.from + lastResult.length });
    setStatus?.("AI Proposal \u5df2\u901a\u8fc7\u516c\u5171\u7f16\u8f91\u63a5\u53e3\u5e94\u7528");
  }

  // Positions are explicitly UTF-16, matching DocumentProtocol. No rounding or clamping.
  function parseInsertTarget(spec) {
    const text = String(spec || "").trim();
    if (!text) return null;
    if (/^#[1-9][0-9]*$/.test(text)) {
      const n = Number(text.slice(1));
      return Number.isSafeInteger(n) ? n - 1 : NaN;
    }
    const pair = text.match(/^([1-9][0-9]*)\s*[:\uFF1A,\uFF0C]\s*([1-9][0-9]*)$/);
    if (pair) {
      const line = Number(pair[1]), column = Number(pair[2]);
      if (!Number.isSafeInteger(line) || !Number.isSafeInteger(column)) return NaN;
      const start = editor.getLineStart(line);
      if (!Number.isFinite(start)) return NaN;
      const end = editor.getLineBounds(start).to;
      const offset = start + column - 1;
      return offset <= end ? offset : NaN;
    }
    if (/^[1-9][0-9]*$/.test(text)) {
      const line = Number(text);
      return Number.isSafeInteger(line) ? editor.getLineStart(line) : NaN;
    }
    return NaN;
  }

  async function clearOutput() {
    const activeRequest = requestId;
    requestId = null;
    if (current) current.invalidated = true;
    lastResult = "";
    lastOriginal = "";
    lastRequest = null;
    current = null;
    activeStream = null;
    messages.replaceChildren();
    followOutput = true;
    resultActions.hidden = true;
    setBusy(false);
    pendingStream = [];
    if (activeRequest && runtime.available) {
      try { await runtime.call("ai_cancel", activeRequest); } catch { /* already gone */ }
    }
  }

  editor.addEventListener("document.ready", () => {
    switchDocumentSession();
  });
  editor.addEventListener("document.change", () => {
    if (current) current.invalidated = true;
    updateResultWarning();
  });

  runtime.addEventListener("ai:stream", event => {
    const payload = event.detail || {};
    if (!activeStream) return;
    if (!activeStream.id) {
      if (activeStream.stopped) return;
      const previous = pendingStream.at(-1);
      if (payload.type === "delta" && previous?.type === "delta" && payload.id === previous.id) {
        previous.text = String(previous.text || "") + String(payload.text || "");
      } else {
        pendingStream.push({ ...payload });
        if (pendingStream.length > 512) pendingStream.shift();
      }
      return;
    }
    handleStreamPayload(payload);
  });

  runtime.addEventListener("ai:templatesChanged", () => {
    void loadTemplates().catch(error => { status.textContent = error.message || "模板刷新失败"; });
  });
  scopeSelect.addEventListener("change", () => { captureSelection(); updateScopeHint(); renderChips(); });
  retrievalSelect.addEventListener("change", () => { retrievalFromAt = false; updateScopeHint(); renderChips(); });
  function showAdvancedOptions(visible) {
    targetbar.hidden = !visible;
    optionsButton.setAttribute("aria-expanded", String(visible));
  }
  optionsButton.addEventListener("click", () => showAdvancedOptions(targetbar.hidden));
  input.addEventListener("input", event => { if (!event.isComposing) renderAtMenu(); });
  input.addEventListener("compositionend", renderAtMenu);
  input.addEventListener("click", () => { if (!atMenu.hidden) renderAtMenu(); });
  input.addEventListener("keydown", event => {
    if (event.isComposing || event.keyCode === 229) return;
    if (event.key === "Enter") {
      closeAtMenu();
      if (event.ctrlKey || event.metaKey) {
        event.preventDefault();
        void submitTask();
      }
      return;
    }
    if (atMenu.hidden) return;
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeAtMenu(); return; }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault(); atActive = (atActive + (event.key === "ArrowDown" ? 1 : -1) + atItems.length) % atItems.length;
      [...atMenu.children].forEach((node, index) => node.setAttribute("aria-selected", String(index === atActive))); return;
    }
    if (event.key === "Tab" && !event.shiftKey) {
      event.preventDefault(); void applyAtItem(atItems[atActive]);
    }
  });
  panel.querySelector('[data-action="send"]').addEventListener("click", () => void submitTask());
  agentButton.addEventListener("click", () => void submitAgentQuestion());
  panel.querySelector('[data-action="stop"]').addEventListener("click", stopStream);
  retryButton.addEventListener("click", retryTask);
  panel.querySelector('[data-action="recapture"]').addEventListener("click", () => {
    captureSelection();
    setStatus?.("已重新读取当前选区");
  });
  panel.querySelector('[data-action="close"]').addEventListener("click", () => close());
  panel.querySelector('[data-action="clear"]').addEventListener("click", () => void clearOutput());
  panel.querySelector('[data-action="copy"]').addEventListener("click", async event => {
    const button = event.currentTarget;
    const ok = await copyText(lastResult);
    const label = button.textContent;
    button.textContent = ok ? "已复制" : "复制失败";
    setTimeout(() => { button.textContent = label; }, 1200);
  });
  panel.querySelector('[data-action="replace"]').addEventListener("click", () => applyResult("replace"));
  panel.querySelector('[data-action="insert"]').addEventListener("click", () => applyResult("insert"));
  panel.querySelector('[data-action="insert-at"]').addEventListener("click", () => applyResult("insert-at"));
  panel.querySelector('[data-action="explain"]').addEventListener("click", () => void explainResult());
  panel.querySelector('[data-template-action="close"]').addEventListener("click", () => { templateManager.hidden = true; templateForm.hidden = true; });
  panel.querySelector('[data-template-action="new"]').addEventListener("click", () => fillTemplateForm());
  panel.querySelector('[data-template-action="cancel"]').addEventListener("click", () => {
    // Reuse the same fill/render helpers as the list: a cancelled edit must not
    // leave the edited template id (or its delete button) live in the form.
    fillTemplateForm();
    templateForm.hidden = true;
    renderTemplateManager();
  });
  templateForm.addEventListener("submit", async event => {
    event.preventDefault();
    const data = {
      id: templateForm.elements.template_id.value.trim(),
      name: templateForm.elements.name.value.trim(),
      description: templateForm.elements.description.value.trim(),
      prompt: templateForm.elements.prompt.value.trim(),
      scope: templateForm.elements.scope.value,
      result_mode: templateForm.elements.result_mode.value,
      without_selection: templateForm.elements.without_selection.value,
      use_nearby: templateForm.elements.use_nearby.checked,
    };
    if (!data.name || !data.prompt) {
      status.textContent = "请填写模板名称和提示词";
      return;
    }
    if (data.without_selection === "preceding" && (data.scope !== "auto" || data.result_mode !== "insert")) {
      status.textContent = "光标前文续写请选择：自动范围 + 插入光标处";
      return;
    }
    const result = await runtime.call("ai_template_save", data);
    if (!result?.ok) { status.textContent = result?.error || "模板保存失败"; return; }
    status.textContent = "模板已保存";
    templateForm.hidden = true;
    await loadTemplates();
    if (result.template?.id) selectTask(result.template.id);
  });
  templateDelete.addEventListener("click", async () => {
    const id = templateForm.elements.template_id.value.trim();
    if (!id) return;
    const label = templateCache.find(entry => entry.id === id)?.name || id;
    const builtin = templateCache.find(entry => entry.id === id)?.builtin;
    if (!window.confirm(builtin ? `恢复模板“${label}”的内置示例吗？` : `确定删除模板“${label}”吗？删除后无法恢复。`)) return;
    const result = await runtime.call("ai_template_delete", id);
    if (!result?.ok) { status.textContent = result?.error || "模板删除失败"; return; }
    if (selectedTemplateId === id) selectedTemplateId = "";
    status.textContent = builtin ? "已恢复内置模板示例" : "模板已删除";
    templateForm.hidden = true;
    await loadTemplates();
  });
  // The document selection is the AI target, so re-read it whenever the panel
  // regains attention instead of trusting a stale capture.
  panel.addEventListener("focusin", () => captureSelection());

  // A docked panel owns no pointer geometry and no viewport subscription: the
  // shell layout decides where it is, and Esc (or the header control) hides it.
  window.addEventListener("keydown", event => {
    if (event.key !== "Escape" || panel.hidden || event.isComposing || event.keyCode === 229) return;
    if (!moreTools.hidden) { showMoreTools(false); moreButton.focus(); return; }
    if (workView === "conversation" && !templateManager.hidden) {
      templateManager.hidden = true;
      templateForm.hidden = true;
      return;
    }
    close();
  });

  async function open() {
    if (!enabled) return;
    showWorkView("conversation");
    revealPanel();
    captureSelection();
    if (templatesLoaded) return;
    templatesLoaded = true;
    try {
      await loadTemplates();
      const aiStatus = await runtime.call("ai_status");
      if (!activeStream) status.textContent = aiStatus?.modelExists ? (aiStatus.loaded ? "模型已加载" : "模型就绪") : "未配置模型";
    } catch (error) { templatesLoaded = false; throw error; }
  }

  async function openTemplates() {
    await open();
    if (!enabled) return;
    // The AI menu must use the same native editor as the task dropdown.
    if (await openTemplateEditor({ action: "manage" })) {
      templateManager.hidden = true;
      templateForm.hidden = true;
      return;
    }
    templateManager.hidden = false;
    templateForm.hidden = true;
    renderTemplateManager();
  }

  async function rewrite(mode) {
    await open();
    if (!enabled) return;
    selectTask(MODE_TO_TEMPLATE[mode] || "official_polish");
    input.focus();
  }

  function close() {
    showMoreTools(false);
    showAdvancedOptions(false);
    closeAtMenu();
    templateManager.hidden = true;
    templateForm.hidden = true;
    const wasVisible = !panel.hidden;
    panel.hidden = true;
    if (resizer) resizer.element.hidden = true;
    if (wasVisible) onVisibilityChange?.(false);
  }

  function setVisible(visible) {
    if (visible && !enabled) return false;
    const next = Boolean(visible);
    // Idempotent: a persisted preference reapplied by a settings reload must not
    // re-open (and therefore reset) an already visible panel.
    if (next === !panel.hidden) return next;
    if (next) void open();
    else close();
    return next;
  }

  async function toggle() {
    if (!panel.hidden) {
      close();
      return false;
    }
    await open();
    return true;
  }

  return Object.freeze({
    setEnabled(value) {
      const next = Boolean(value);
      if (enabled === next) return;
      enabled = next;
      if (!enabled) { stopStream(); close(); }
    },
    setReviewEnabled(value) {
      panel.querySelector('[data-work-view="review"]').hidden = !value;
      checker.setEnabled(value);
    },
    checker,
    syncToolkitTheme,
    get workView() { return workView; },
    open,
    async prefillQuestion(question) {
      await open();
      if (!enabled) return false;
      selectTask('');
      input.value = String(question || '').slice(0, 3200);
      scopeSelect.value = 'document';
      updateScopeHint();
      input.focus();
      return true;
    },
    openTemplates,
    close,
    toggle,
    setVisible,
    captureSelection,
    rewrite,
    get visible() { return !panel.hidden; },
  });
}

export function createAISettingsDialog({ runtime, setStatus }) {
  let aiDefaults = {};
  const overlay = document.createElement("div");
  overlay.className = "ai-model-settings-overlay";
  overlay.hidden = true;
  overlay.innerHTML = `
    <section class="ai-model-settings" role="dialog" aria-modal="true" aria-label="AI 模型设置">
      <header>
        <div><strong>AI 模型设置</strong><span class="ai-model-state">llama.cpp</span></div>
        <button type="button" data-action="close" aria-label="关闭">${iconMarkup("close")}</button>
      </header>
      <div class="ai-model-settings-body">
        <label><span>模型来源</span><select data-ai-setting="provider"><option value="llama.cpp">本地模型 (llama.cpp)</option><option value="openai-compatible">外部 API (OpenAI 兼容)</option></select></label>
        <div class="ai-cloud-fields" data-ai-cloud hidden>
          <label><span>API Base URL</span><input type="url" data-ai-setting="api_base_url" placeholder="https://api.example.com/v1" spellcheck="false"></label>
          <label><span>模型 ID</span><input type="text" data-ai-setting="api_model" placeholder="model-id" spellcheck="false"></label>
          <label><span>API Key（留空保持原密钥）</span><input type="password" data-ai-setting="api_key" autocomplete="new-password" placeholder="仅 Windows 本机加密保存"></label>
          <p class="ai-model-hint">选择外部 API 后，所引用的文档、选区和知识片段会发送给该服务。不会自动切换到云端。</p>
          <button type="button" data-action="test-cloud">测试连接</button>
        </div>
        <div data-ai-local>
        <label class="ai-model-path-row">
          <span>GGUF 模型</span>
          <div><input type="text" data-ai-setting="model_path" spellcheck="false"><button type="button" data-action="choose-model">选择…</button></div>
        </label>
        <div class="ai-model-grid">
          <label><span>上下文 n_ctx</span><input type="number" min="512" step="512" data-ai-setting="n_ctx"></label>
          <label><span>最大输出</span><input type="number" min="1" step="128" data-ai-setting="max_tokens"></label>
          <label><span>温度</span><input type="number" min="0" max="2" step="0.05" data-ai-setting="temperature"></label>
          <label><span>改写温度</span><input type="number" min="0" max="2" step="0.05" data-ai-setting="rewrite_temperature"></label>
          <label><span>GPU layers</span><input type="number" step="1" data-ai-setting="n_gpu_layers"></label>
          <label><span>CPU threads</span><input type="number" min="1" step="1" placeholder="自动" data-ai-setting="n_threads"></label>
        </div>
        </div>
        <p class="ai-model-hint">配置保存在本地；云端密钥在 Windows 使用用户级加密保护。</p>
      </div>
      <footer>
        <button type="button" data-action="defaults">恢复默认</button>
        <span></span>
        <button type="button" data-action="cancel">取消</button>
        <button type="button" class="primary" data-action="save">保存</button>
      </footer>
    </section>`;
  document.body.appendChild(overlay);

  const state = overlay.querySelector(".ai-model-state");
  const controls = Object.fromEntries(
    [...overlay.querySelectorAll("[data-ai-setting]")].map(node => [node.dataset.aiSetting, node])
  );

  function toggleProvider() {
    const cloud = controls.provider.value === "openai-compatible";
    overlay.querySelector("[data-ai-cloud]").hidden = !cloud;
    overlay.querySelector("[data-ai-local]").hidden = cloud;
  }

  function fill(config = {}) {
    const merged = { ...aiDefaults, ...config };
    for (const [key, control] of Object.entries(controls)) {
      const value = merged[key];
      control.value = key === "api_key" ? "" : (value == null ? "" : String(value));
    }
    toggleProvider();
  }

  function collect() {
    return {
      provider: controls.provider.value,
      api_base_url: controls.api_base_url.value.trim(),
      api_model: controls.api_model.value.trim(),
      ...(controls.api_key.value ? { api_key: controls.api_key.value } : {}),
      model_path: controls.model_path.value.trim(),
      n_ctx: controls.n_ctx.value,
      max_tokens: controls.max_tokens.value,
      temperature: controls.temperature.value,
      rewrite_temperature: controls.rewrite_temperature.value,
      n_gpu_layers: controls.n_gpu_layers.value,
      n_threads: controls.n_threads.value.trim() || null,
    };
  }

  async function load() {
    const result = await runtime.call("ai_config_snapshot");
    if (!result?.ok) {
      setStatus?.(`模型设置读取失败：${result?.error || "unknown"}`);
      return false;
    }
    aiDefaults = result.defaults || aiDefaults;
    fill(result.config);
    const status = result.status || {};
    state.textContent = result.config?.provider === "openai-compatible" ? "外部 API · 未测试" :
      (status.modelExists ? (status.loaded ? "模型已加载" : "模型就绪") : "模型路径无效");
    return true;
  }

  async function chooseModel() {
    const result = await runtime.call("ai_choose_model");
    if (!result?.ok) {
      setStatus?.(`选择模型失败：${result?.error || "unknown"}`);
      return;
    }
    if (!result.cancelled && result.path) controls.model_path.value = result.path;
  }

  async function save() {
    const result = await runtime.call("ai_config_update", collect());
    if (!result?.ok) {
      setStatus?.(`模型设置保存失败：${result?.error || "unknown"}`);
      return false;
    }
    const status = result.status || {};
    state.textContent = controls.provider.value === "openai-compatible" ? "外部 API 已配置" : (status.modelExists ? "模型就绪" : "模型路径无效");
    controls.api_key.value = "";
    setStatus?.("模型设置已保存；后续请求使用选定模型");
    close();
    return true;
  }

  async function open() {
    if (!runtime.available) {
      setStatus?.("浏览器模式：本地模型设置需要桌面 Runtime");
      return;
    }
    await load();
    overlay.hidden = false;
  }

  function close() { overlay.hidden = true; }

  controls.provider.addEventListener("change", toggleProvider);
  overlay.querySelector('[data-action="test-cloud"]').addEventListener("click", async () => {
    state.textContent = "正在测试…";
    const result = await runtime.call("ai_test_connection", collect());
    if (result?.ok) {
      state.textContent = "连接成功";
      setStatus?.("外部模型连接测试成功");
    } else {
      state.textContent = "连接失败";
      setStatus?.(`连接测试失败：${result?.error || "请检查地址、Key 和模型 ID"}`);
    }
  });
  overlay.querySelector('[data-action="close"]').addEventListener("click", close);
  overlay.querySelector('[data-action="cancel"]').addEventListener("click", close);
  overlay.querySelector('[data-action="choose-model"]').addEventListener("click", () => void chooseModel());
  overlay.querySelector('[data-action="save"]').addEventListener("click", () => void save());
  overlay.querySelector('[data-action="defaults"]').addEventListener("click", () => fill(aiDefaults));
  overlay.addEventListener("click", event => { if (event.target === overlay) close(); });

  return Object.freeze({ open, close, load });
}
