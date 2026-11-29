function headingText(editor, item) {
  // Outline consumes Structure/Presentation anchors; it does not parse Markdown
  // and it does not copy the document: contentRange works for both ATX and
  // Setext headings and avoids leaking marker text into the shell label.
  const contentFrom = Number(item?.data?.contentRange?.from);
  const contentTo = Number(item?.data?.contentRange?.to);
  if (Number.isInteger(contentFrom) && Number.isInteger(contentTo) && contentTo >= contentFrom) {
    return String(editor.getTextRange?.(contentFrom, contentTo) ?? "").trim();
  }
  const from = Math.max(0, Number(item?.source?.from) || 0);
  const to = Math.max(from, Number(item?.source?.to) || from);
  return String(editor.getTextRange?.(from, to) ?? "").trim();
}

export function createOutlinePanel({ editor, setStatus }) {
  const sidebar = document.querySelector("#sidebar");
  const list = sidebar?.querySelector(".outline-list");
  const count = sidebar?.querySelector(".outline-count");
  const foldAllButton = sidebar?.querySelector("#outline-fold-all");
  const closeButton = sidebar?.querySelector("#collapse-sidebar-btn");
  // Transient outline UI state, keyed by source anchor. Never persisted to Source.
  const folded = new Set();
  const documentFolds = new Map();
  globalThis.window?.addEventListener?.('document.closed', event => documentFolds.delete(event.detail.documentId));
  let outlineDocumentId = editor.getDocumentState?.().documentId;
  let anchors = [];
  let activeButton = null;

  function highlightCurrentSection() {
    const position = Number(editor.getSelection?.()?.head ?? editor.getSelection?.()?.from ?? 0);
    let low = 0, high = anchors.length - 1, found = -1;
    while (low <= high) {
      const mid = (low + high) >> 1;
      if (anchors[mid].position <= position) { found = mid; low = mid + 1; }
      else high = mid - 1;
    }
    const next = anchors[found]?.button || null;
    if (next === activeButton) return;
    activeButton?.classList.remove('active');
    activeButton?.removeAttribute('aria-current');
    activeButton = next;
    activeButton?.classList.add('active');
    activeButton?.setAttribute('aria-current', 'location');
  }

  // Presentation remains authoritative; both refresh and fold-all consume
  // the same ordered heading projection without parsing Markdown twice.
  function presentationHeadings() {
    return (editor.getPresentation()?.items ?? [])
      .filter(item => item.renderer === "heading")
      .sort((a, b) => Number(a.source?.from || 0) - Number(b.source?.from || 0));
  }

  function refresh() {
    if (!list) return;
    const headings = presentationHeadings();
    list.replaceChildren();
    anchors = [];
    activeButton = null;
    if (count) count.textContent = headings.length ? `${headings.length}` : "";
    if (!headings.length) {
      const empty = document.createElement("div");
      empty.className = "outline-empty";
      empty.textContent = "暂无文档结构";
      list.appendChild(empty);
      if (foldAllButton) {
        foldAllButton.disabled = true;
        foldAllButton.textContent = "全部折叠";
      }
      return;
    }
    const stack = [];
    const validFoldKeys = new Set();
    for (let index = 0; index < headings.length; index++) {
      const item = headings[index];
      const level = Math.min(6, Math.max(1, Number(item.data?.level) || 1));
      const key = `${Number(item.source?.from || 0)}:${level}`;
      validFoldKeys.add(key);
      while (stack.length && stack[stack.length - 1].level >= level) stack.pop();
      const hiddenByAncestor = stack.some(parent => folded.has(parent.key));
      const nextLevel = Math.min(6, Math.max(1, Number(headings[index + 1]?.data?.level) || 1));
      const hasChildren = index + 1 < headings.length && nextLevel > level;
      const row = document.createElement("div");
      row.className = `outline-row level-${level}`;
      row.hidden = hiddenByAncestor;
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "outline-fold";
      toggle.textContent = hasChildren ? (folded.has(key) ? "▸" : "▾") : "";
      toggle.disabled = !hasChildren;
      toggle.title = folded.has(key) ? "展开子标题" : "折叠子标题";
      toggle.setAttribute("aria-label", toggle.title);
      if (hasChildren) {
        toggle.setAttribute("aria-expanded", String(!folded.has(key)));
        toggle.addEventListener("click", () => {
          if (folded.has(key)) folded.delete(key); else folded.add(key);
          refresh();
        });
      }
      const button = document.createElement("button");
      button.type = "button";
      button.className = `outline-item level-${level}`;
      button.textContent = headingText(editor, item) || `标题 ${level}`;
      anchors.push({ position: Number(item.source?.from || 0), button });
      button.addEventListener("click", () => {
        const at = Number(item.source?.from || 0);
        const moved = editor.navigateTo?.({ anchor: at });
        if (moved !== false) {
          list.querySelectorAll(".outline-item.active").forEach(node => {
            node.classList.remove("active");
            node.removeAttribute("aria-current");
          });
          button.classList.add("active");
          button.setAttribute("aria-current", "location");
        }
        setStatus?.(moved === false ? "定位失败" : `定位 · ${button.textContent}`);
      });
      row.append(toggle, button);
      list.appendChild(row);
      stack.push({ key, level });
    }
    for (const key of folded) if (!validFoldKeys.has(key)) folded.delete(key);
    if (foldAllButton) {
      const collapsible = headings.some((item, index) =>
        Number(headings[index + 1]?.data?.level) > Number(item.data?.level));
      const anyCollapsed = [...folded].some(key => validFoldKeys.has(key));
      foldAllButton.disabled = !collapsible;
      foldAllButton.textContent = anyCollapsed ? "全部展开" : "全部折叠";
      foldAllButton.title = foldAllButton.textContent;
      foldAllButton.setAttribute("aria-label", foldAllButton.textContent);
    }
    highlightCurrentSection();
  }

  foldAllButton?.addEventListener("click", () => {
    const headings = presentationHeadings();
    const parentKeys = headings.slice(0, -1)
      .filter((item, index) => Number(headings[index + 1]?.data?.level) > Number(item.data?.level))
      .map(item => `${Number(item.source?.from || 0)}:${Math.min(6, Math.max(1, Number(item.data?.level) || 1))}`);
    if (parentKeys.some(key => folded.has(key))) folded.clear();
    else for (const key of parentKeys) folded.add(key);
    refresh();
  });

  function activateTab(name) {
    sidebar?.querySelectorAll(".tab-btn").forEach(button => button.classList.toggle("active", button.dataset.tab === name));
    sidebar?.querySelectorAll(".sidebar-panel").forEach(panel => panel.classList.toggle("active", panel.id === `panel-${name}`));
    if (name === "outline") refresh();
  }

  sidebar?.querySelectorAll(".tab-btn").forEach(button => button.addEventListener("click", () => activateTab(button.dataset.tab)));
  closeButton?.addEventListener("click", () => close());

  function open() {
    sidebar?.classList.remove("collapsed");
    if (sidebar?.querySelector('.tab-btn[data-tab="outline"]')?.classList.contains("active")) refresh();
    setStatus?.("大纲");
  }
  function close() { sidebar?.classList.add("collapsed"); }
  function toggle() { sidebar?.classList.contains("collapsed") ? open() : close(); }

  // ACK precedes the new Structure/Presentation projection. Consume only the
  // editor's accepted update (request ownership, document and revision checked
  // there), rather than reading old anchors on commit. Selection/scroll events
  // do not enter this path, and Outline never requests or parses a projection.
  editor.addEventListener("presentation.update", refresh);
  // Clear the previous document while the new projection is in flight.
  editor.addEventListener("document.ready", () => {
    const id = editor.getDocumentState?.().documentId;
    if (id !== outlineDocumentId) {
      documentFolds.set(outlineDocumentId, new Set(folded));
      folded.clear();
      for (const key of documentFolds.get(id) || []) folded.add(key);
      outlineDocumentId = id;
    }
    refresh();
  });
  editor.addEventListener('selection.change', highlightCurrentSection);
  editor.addEventListener('navigation', highlightCurrentSection);
  refresh();
  return Object.freeze({ open, close, toggle, refresh, activateTab, get visible() { return !sidebar?.classList.contains("collapsed"); } });
}
