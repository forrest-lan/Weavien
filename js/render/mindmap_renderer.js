const SVG_NS = "http://www.w3.org/2000/svg";

function svgElement(name, attributes = {}) {
  const element = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attributes)) {
    element.setAttribute(key, String(value));
  }
  return element;
}

function visualWidth(text) {
  let width = 0;
  for (const char of String(text ?? "")) width += char.codePointAt(0) > 0x2ff ? 2 : 1;
  return width;
}

function wrapLabel(label, maxUnits = 20, maxLines = 3) {
  const source = String(label ?? "").trim();
  if (!source) return [""];
  const lines = [];
  let current = "";
  let units = 0;
  for (const char of source) {
    const size = char.codePointAt(0) > 0x2ff ? 2 : 1;
    if (current && units + size > maxUnits) {
      lines.push(current);
      current = char;
      units = size;
      if (lines.length >= maxLines - 1) break;
    } else {
      current += char;
      units += size;
    }
  }
  if (current && lines.length < maxLines) lines.push(current);
  if (!lines.length) lines.push(source);
  if (lines.join("").length < source.length) {
    const last = lines.length - 1;
    lines[last] = `${lines[last].replace(/…$/, "")}…`;
  }
  return lines;
}

function normalizeNode(raw, depth = 0, keepEmpty = false) {
  if (!raw || typeof raw !== "object") return null;
  const label = String(raw.label ?? "").trim();
  if (!label && !keepEmpty) return null;
  const children = Array.isArray(raw.children)
    ? raw.children.map(child => normalizeNode(child, depth + 1, keepEmpty)).filter(Boolean)
    : [];
  return {
    id: raw.id === undefined || raw.id === null ? "" : String(raw.id),
    label,
    children,
    depth,
    virtual: Boolean(raw.virtual),
  };
}

function layoutTree(root) {
  const nodes = [];
  const edges = [];
  const depthGap = 210;
  const leafGap = 68;
  const left = 28;
  const top = 40;
  let leafIndex = 0;
  let maxDepth = 0;

  function visit(node, depth, parent = null) {
    maxDepth = Math.max(maxDepth, depth);
    const lines = wrapLabel(node.label, depth === 0 ? 22 : 18, 3);
    const boxHeight = 30 + Math.max(0, lines.length - 1) * 17;
    const widthUnits = Math.max(4, ...lines.map(visualWidth));
    const boxWidth = Math.max(depth === 0 ? 140 : 110, Math.min(depth === 0 ? 210 : 175, widthUnits * 7.5 + 28));
    const record = {
      node,
      depth,
      lines,
      boxWidth,
      boxHeight,
      x: left + depth * depthGap,
      y: 0,
    };
    nodes.push(record);

    if (!node.children.length) {
      record.y = top + leafIndex * leafGap;
      leafIndex += 1;
    } else {
      const children = node.children.map(child => visit(child, depth + 1, record));
      record.y = children.reduce((sum, child) => sum + child.y, 0) / children.length;
    }
    if (parent) edges.push({ from: parent, to: record });
    return record;
  }

  visit(root, 0);
  const minY = Math.min(...nodes.map(node => node.y - node.boxHeight / 2), 0);
  if (minY < 18) {
    const delta = 18 - minY;
    for (const node of nodes) node.y += delta;
  }
  const maxBoxWidth = Math.max(...nodes.map(node => node.boxWidth), 140);
  const width = Math.max(620, left * 2 + maxDepth * depthGap + maxBoxWidth + 24);
  const maxY = Math.max(...nodes.map(node => node.y + node.boxHeight / 2), 180);
  const height = Math.max(220, maxY + 34);
  return { nodes, edges, width, height };
}

function appendText(group, lines, x, y, className) {
  const text = svgElement("text", { x, y, class: className });
  lines.forEach((line, index) => {
    const tspan = svgElement("tspan", { x, dy: index === 0 ? 0 : 17 });
    tspan.textContent = line;
    text.appendChild(tspan);
  });
  group.appendChild(text);
}

// Alpha14.8.41: one caption-free canvas builder shared by the read-only
// projection and the in-place editor, so entering/leaving the TempView keeps the
// same geometry. Both callers stay renderer-only: the canvas is geometry plus
// data attributes, never editor authority.
function buildMindmapCanvas(root, ariaLabel) {
  const layout = layoutTree(root);
  const svg = svgElement("svg", {
    class: "wv-mindmap-svg",
    viewBox: `0 0 ${layout.width} ${layout.height}`,
    role: "img",
    "aria-label": ariaLabel,
  });

  const edges = svgElement("g", { class: "wv-mindmap-edges" });
  for (const edge of layout.edges) {
    const x1 = edge.from.x + edge.from.boxWidth;
    const y1 = edge.from.y;
    const x2 = edge.to.x;
    const y2 = edge.to.y;
    const mid = (x1 + x2) / 2;
    edges.appendChild(svgElement("path", {
      d: `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`,
      class: "wv-mindmap-edge",
      fill: "none",
    }));
  }
  svg.appendChild(edges);

  const nodeLayer = svgElement("g", { class: "wv-mindmap-nodes" });
  for (const item of layout.nodes) {
    const group = svgElement("g", {
      class: `wv-mindmap-node${item.depth === 0 ? " is-root" : ""}${item.node.virtual ? " is-virtual" : ""}`,
      transform: `translate(${item.x}, ${item.y - item.boxHeight / 2})`,
      // The transient editor keys its model locally ("new:1" for a session node
      // that has no source id yet); the read-only projection has no local key
      // and falls back to the source id Python handed over.
      "data-node-id": item.node.key === undefined || item.node.key === null ? item.node.id : item.node.key,
    });
    group.appendChild(svgElement("rect", {
      width: item.boxWidth,
      height: item.boxHeight,
      rx: item.depth === 0 ? 12 : 9,
      ry: item.depth === 0 ? 12 : 9,
    }));
    appendText(
      group,
      item.lines,
      14,
      20,
      item.depth === 0 ? "wv-mindmap-label is-root" : "wv-mindmap-label",
    );
    nodeLayer.appendChild(group);
  }
  svg.appendChild(nodeLayer);
  return { svg, layout, nodeLayer };
}

function buildMindmap(data) {
  const wrap = document.createElement("div");
  wrap.className = "wv-mindmap-view";
  wrap.setAttribute("role", "group");
  wrap.setAttribute("aria-label", "思维导图");

  const root = normalizeNode(data?.tree);
  if (!root) {
    const fallback = document.createElement("div");
    fallback.className = "wv-mindmap-empty";
    fallback.textContent = Array.isArray(data?.warnings) && data.warnings[0]
      ? String(data.warnings[0])
      : "思维导图暂无可显示内容";
    wrap.appendChild(fallback);
    return wrap;
  }

  const count = Number(data?.count) || 0;
  const { svg, layout } = buildMindmapCanvas(
    root,
    `思维导图，共 ${count || layout.nodes.length} 个节点`,
  );
  wrap.appendChild(svg);
  return wrap;
}

function keyOfNode(node) {
  if (!node || typeof node !== "object") return "";
  return String(node.key ?? node.id ?? "");
}

// Alpha14.8.42: Mindmap TempView v3.
//
// The transient view owns a real, mutable topology model: the map itself is the
// editor, so add/delete/indent/outdent/reorder really change what `collect()`
// would propose. Python Structure stays the authority that validates ids and
// depths against the confirmed source projection, and the renderer never sends
// source coordinates, line numbers or raw Markdown.
function buildTempMindmap(data) {
  const wrap = document.createElement("div");
  wrap.className = "wv-mindmap-temp";

  const hint = document.createElement("p");
  hint.className = "wv-mindmap-temp-hint";
  hint.textContent = "点击节点就地修改文字：Enter 提交并新增同级，Tab 提交并新增子节点，Shift+Tab 升级，Shift+Enter 仅提交，Alt+↑↓ 调整同级顺序，Delete 删除该节点及其分支，Esc 取消本次修改。选中节点后可 Tab 新增子节点、Shift+Tab 缩进、Alt+↑↓ 调整顺序、Space 折叠。";
  wrap.appendChild(hint);

  const stage = document.createElement("div");
  stage.className = "wv-mindmap-temp-stage";
  stage.tabIndex = 0;
  stage.setAttribute("role", "application");
  stage.setAttribute("aria-label", "思维导图编辑区");
  wrap.appendChild(stage);

  const source = data?.tree && typeof data.tree === "object" ? data.tree : null;
  const wrapper = source?.virtual ? source : null;
  const model = [];
  const collapsed = new Set();
  const history = [];
  const future = [];
  let newKeySeq = 0;
  let rendered = null;
  let editor = null;
  let editingKey = "";
  let selectedKey = "";
  let searchIndex = -1;
  let observer = null;

  // ------------------------------------------------------------ model helpers
  function nextKey() {
    newKeySeq += 1;
    return `new:${newKeySeq}`;
  }

  function adopt(raw) {
    if (!raw || typeof raw !== "object") return null;
    const id = raw.id === undefined || raw.id === null ? "" : String(raw.id);
    const node = {
      key: id || nextKey(),
      id,
      label: String(raw.label ?? "").trim(),
      children: [],
    };
    const children = Array.isArray(raw.children) ? raw.children : [];
    for (const child of children) {
      const adopted = adopt(child);
      if (adopted) node.children.push(adopted);
    }
    return node;
  }

  // A virtual multi-root wrapper is display scaffolding: it flattens into
  // sibling depth-0 model roots exactly like it does in the proposal.
  function collectRoots(raw) {
    if (!raw || typeof raw !== "object") return [];
    if (raw.virtual) {
      const out = [];
      for (const child of Array.isArray(raw.children) ? raw.children : []) out.push(...collectRoots(child));
      return out;
    }
    const node = adopt(raw);
    return node ? [node] : [];
  }

  model.push(...collectRoots(source));

  function* walkModel(list) {
    for (const node of list) {
      yield node;
      yield* walkModel(node.children);
    }
  }

  function locate(key, list = model, path = []) {
    if (!key) return null;
    for (let index = 0; index < list.length; index += 1) {
      const node = list[index];
      const next = path.concat([{ list, index, node }]);
      if (node.key === key) return next;
      const found = locate(key, node.children, next);
      if (found) return found;
    }
    return null;
  }

  function nodeFor(key) {
    const path = locate(key);
    return path ? path[path.length - 1].node : null;
  }

  function makeNode(label) {
    return { key: nextKey(), id: "", label, children: [] };
  }

  function snapshotModel() {
    return JSON.stringify(model);
  }

  function pushHistory() {
    history.push(snapshotModel());
    if (history.length > 50) history.shift();
    future.length = 0;
  }

  function pruneCollapsed() {
    const live = new Set();
    for (const node of walkModel(model)) live.add(node.key);
    for (const key of [...collapsed]) if (!live.has(key)) collapsed.delete(key);
  }

  function restoreModel(json) {
    let parsed = [];
    try {
      parsed = JSON.parse(json);
    } catch (error) {
      parsed = [];
    }
    if (!Array.isArray(parsed)) parsed = [];
    model.length = 0;
    for (const node of parsed) model.push(node);
    for (const node of walkModel(model)) {
      const match = /^new:(\d+)$/.exec(String(node.key ?? ""));
      if (match) newKeySeq = Math.max(newKeySeq, Number(match[1]));
    }
    pruneCollapsed();
    if (!nodeFor(selectedKey)) selectedKey = keyOfNode(model[0]);
    renderCanvas();
  }

  // --------------------------------------------------------------- operations
  function addChild(key) {
    const path = locate(key);
    if (!path) return "";
    const parent = path[path.length - 1].node;
    pushHistory();
    const node = makeNode("新节点");
    parent.children.push(node);
    collapsed.delete(key);
    selectedKey = node.key;
    renderCanvas();
    return node.key;
  }

  function addSibling(key) {
    const path = locate(key);
    if (!path) return "";
    const entry = path[path.length - 1];
    pushHistory();
    const node = makeNode("新节点");
    entry.list.splice(entry.index + 1, 0, node);
    if (path.length >= 2) collapsed.delete(path[path.length - 2].node.key);
    selectedKey = node.key;
    renderCanvas();
    return node.key;
  }

  function removeSubtree(key) {
    const path = locate(key);
    if (!path) return;
    const entry = path[path.length - 1];
    const neighbour = entry.list[entry.index + 1]
      ?? entry.list[entry.index - 1]
      ?? (path.length >= 2 ? path[path.length - 2].node : null);
    pushHistory();
    entry.list.splice(entry.index, 1);
    for (const node of walkModel([entry.node])) collapsed.delete(node.key);
    selectedKey = keyOfNode(neighbour);
    renderCanvas();
  }

  // Indent becomes the last child of the previous sibling.
  function indent(key) {
    const path = locate(key);
    if (!path) return false;
    const entry = path[path.length - 1];
    if (entry.index === 0) return false;
    const target = entry.list[entry.index - 1];
    pushHistory();
    entry.list.splice(entry.index, 1);
    target.children.push(entry.node);
    collapsed.delete(target.key);
    selectedKey = key;
    renderCanvas();
    return true;
  }

  // Outdent becomes the next sibling of the parent.
  function outdent(key) {
    const path = locate(key);
    if (!path || path.length < 2) return false;
    const entry = path[path.length - 1];
    const parentEntry = path[path.length - 2];
    pushHistory();
    entry.list.splice(entry.index, 1);
    parentEntry.list.splice(parentEntry.index + 1, 0, entry.node);
    selectedKey = key;
    renderCanvas();
    return true;
  }

  function moveSibling(key, delta) {
    const path = locate(key);
    if (!path) return false;
    const entry = path[path.length - 1];
    const target = entry.index + delta;
    if (target < 0 || target >= entry.list.length) return false;
    pushHistory();
    const [node] = entry.list.splice(entry.index, 1);
    entry.list.splice(target, 0, node);
    selectedKey = key;
    renderCanvas();
    return true;
  }

  function rename(key, label) {
    const node = nodeFor(key);
    if (!node || node.label === label) return;
    pushHistory();
    node.label = label;
    renderCanvas();
  }

  function undo() {
    if (!history.length) return;
    future.push(snapshotModel());
    if (future.length > 50) future.shift();
    restoreModel(history.pop());
  }

  function redo() {
    if (!future.length) return;
    history.push(snapshotModel());
    if (history.length > 50) history.shift();
    restoreModel(future.pop());
  }

  // ---------------------------------------------------------------- rendering
  function projectNode(node) {
    return {
      key: node.key,
      id: node.id,
      label: node.label,
      children: collapsed.has(node.key) ? [] : node.children.map(projectNode),
    };
  }

  function projectionRoot() {
    const children = model.map(projectNode);
    if (wrapper || children.length !== 1) {
      return {
        key: "",
        id: "",
        label: String(wrapper?.label ?? "思维导图"),
        virtual: true,
        children,
      };
    }
    return children[0];
  }

  function orderedItems() {
    if (!rendered) return [];
    return rendered.layout.nodes.filter(item => keyOfNode(item.node));
  }

  function itemByKey(key) {
    return orderedItems().find(item => keyOfNode(item.node) === key) ?? null;
  }

  function markSelected(key) {
    if (!rendered) return;
    for (const group of rendered.svg.querySelectorAll(".wv-mindmap-node")) {
      group.classList.toggle("is-selected", String(group.dataset.nodeId || "") === key);
    }
  }

  function renderCanvas() {
    stage.replaceChildren();
    editor = null;
    editingKey = "";
    if (!source) {
      const empty = document.createElement("div");
      empty.className = "wv-mindmap-empty";
      empty.textContent = "当前思维导图没有可编辑节点，请使用源码编辑。";
      stage.appendChild(empty);
      rendered = null;
      return;
    }

    const total = [...walkModel(model)].length;
    const { svg, layout, nodeLayer } = buildMindmapCanvas(
      projectionRoot(),
      `可编辑思维导图，共 ${total} 个节点`,
    );
    stage.appendChild(svg);
    rendered = { svg, layout };

    for (const item of layout.nodes) {
      const key = keyOfNode(item.node);
      const owner = key ? nodeFor(key) : null;
      if (!owner || !owner.children.length) continue;
      const isCollapsed = collapsed.has(key);
      const toggle = svgElement("g", {
        class: `wv-mindmap-toggle${isCollapsed ? " is-collapsed" : ""}`,
        transform: `translate(${item.x + item.boxWidth + 9}, ${item.y})`,
        "data-toggle-id": key,
        role: "button",
        "aria-label": `${isCollapsed ? "展开" : "折叠"} ${item.node.label || key}`,
      });
      toggle.appendChild(svgElement("circle", { r: 7 }));
      const glyph = svgElement("text", { x: 0, y: 0, "text-anchor": "middle", "dominant-baseline": "central" });
      glyph.textContent = isCollapsed ? "+" : "−";
      toggle.appendChild(glyph);
      nodeLayer.appendChild(toggle);
    }

    svg.addEventListener("click", event => {
      const toggle = event.target?.closest?.(".wv-mindmap-toggle");
      if (toggle) {
        toggleCollapse(String(toggle.dataset.toggleId || ""));
        return;
      }
      const group = event.target?.closest?.(".wv-mindmap-node");
      if (!group) return;
      const key = String(group.dataset.nodeId || "");
      if (!key) return;
      selectedKey = key;
      startEditing(key);
    });

    if (!nodeFor(selectedKey)) selectedKey = keyOfNode(model[0]);
    markSelected(selectedKey);
  }

  function positionEditor() {
    if (!editor || !rendered) return;
    const item = itemByKey(editingKey);
    if (!item) return;
    const box = rendered.svg.getBoundingClientRect();
    const scale = box.width && rendered.layout.width ? box.width / rendered.layout.width : 1;
    editor.style.left = `${item.x * scale}px`;
    editor.style.top = `${(item.y - item.boxHeight / 2) * scale}px`;
    editor.style.width = `${Math.max(52, item.boxWidth * scale)}px`;
    editor.style.height = `${Math.max(24, item.boxHeight * scale)}px`;
    editor.style.fontSize = `${(item.depth === 0 ? 13 : 12.5) * scale}px`;
  }

  function stopEditing({ commit }) {
    const field = editor;
    const key = editingKey;
    const value = field ? String(field.value ?? "").trim() : "";
    editor = null;
    editingKey = "";
    if (field) field.remove();
    if (commit && key) {
      const node = nodeFor(key);
      if (node && node.label !== value) {
        pushHistory();
        node.label = value;
      }
      selectedKey = key;
    }
    renderCanvas();
  }

  function startEditing(key) {
    if (!rendered || !key) return;
    let item = itemByKey(key);
    if (!item) return;
    if (editor) {
      if (editingKey === key) return;
      stopEditing({ commit: true });
      if (!rendered) return;
      item = itemByKey(key);
      if (!item) return;
    }
    selectedKey = key;
    markSelected(key);
    const field = document.createElement("input");
    field.type = "text";
    field.className = "wv-mindmap-temp-input";
    field.value = String(item.node.label ?? "");
    field.setAttribute("aria-label", `节点文字：${item.node.label || key}`);
    field.addEventListener("keydown", event => handleEditorKeyDown(event, key));
    field.addEventListener("blur", () => {
      if (editor === field) stopEditing({ commit: true });
    });
    editor = field;
    editingKey = key;
    stage.appendChild(field);
    positionEditor();
    field.focus();
    const length = field.value.length;
    field.selectionStart = length;
    field.selectionEnd = length;
  }

  function focusNode(key) {
    if (!key) return;
    selectedKey = key;
    markSelected(key);
    if (!rendered) return;
    const group = rendered.svg.querySelector(`.wv-mindmap-node[data-node-id="${key}"]`);
    const box = group?.getBoundingClientRect?.();
    if (!box) return;
    const frame = stage.getBoundingClientRect();
    if (box.top < frame.top) stage.scrollTop -= frame.top - box.top + 12;
    else if (box.bottom > frame.bottom) stage.scrollTop += box.bottom - frame.bottom + 12;
    if (box.left < frame.left) stage.scrollLeft -= frame.left - box.left + 12;
    else if (box.right > frame.right) stage.scrollLeft += box.right - frame.right + 12;
  }

  function toggleCollapse(key) {
    if (!key) return;
    if (editor) stopEditing({ commit: true });
    if (collapsed.has(key)) collapsed.delete(key);
    else collapsed.add(key);
    selectedKey = key;
    renderCanvas();
  }

  function stepNode(key, delta) {
    const keys = orderedItems().map(item => keyOfNode(item.node));
    if (!keys.length) return "";
    const index = keys.indexOf(key);
    const next = index + delta;
    if (next < 0 || next >= keys.length) return "";
    return keys[next];
  }

  function commitLabelThen(key, action) {
    stopEditing({ commit: true });
    action();
    startEditing(key);
  }

  function handleEditorKeyDown(event, key) {
    if (event.isComposing) return;
    const name = event.key;
    if (name === "Escape") {
      event.preventDefault();
      stopEditing({ commit: false });
      return;
    }
    if (event.altKey && (name === "ArrowUp" || name === "ArrowDown")) {
      event.preventDefault();
      commitLabelThen(key, () => moveSibling(key, name === "ArrowUp" ? -1 : 1));
      return;
    }
    if (name === "Enter" && event.shiftKey) {
      event.preventDefault();
      stopEditing({ commit: true });
      return;
    }
    if (name === "Enter") {
      if (event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      stopEditing({ commit: true });
      const created = addSibling(key);
      if (created) startEditing(created);
      return;
    }
    if (name === "Tab" && event.shiftKey) {
      event.preventDefault();
      commitLabelThen(key, () => outdent(key));
      return;
    }
    if (name === "Tab") {
      if (event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      stopEditing({ commit: true });
      const created = addChild(key);
      if (created) startEditing(created);
    }
  }

  function handleStageKeyDown(event) {
    // An in-place field owns every key it consumed; the same event object
    // bubbles here afterwards.
    if (editor || event.isComposing || event.defaultPrevented) return;
    const name = event.key;
    const modifier = event.ctrlKey || event.metaKey;
    if (modifier) {
      const lower = String(name).toLowerCase();
      if (lower === "z") {
        event.preventDefault();
        if (event.shiftKey) redo();
        else undo();
        return;
      }
      if (lower === "y") {
        event.preventDefault();
        redo();
      }
      return;
    }
    if (event.altKey && (name === "ArrowUp" || name === "ArrowDown")) {
      event.preventDefault();
      moveSibling(selectedKey, name === "ArrowUp" ? -1 : 1);
      return;
    }
    if (name === "ArrowDown" || name === "ArrowRight") {
      event.preventDefault();
      const next = stepNode(selectedKey, 1);
      if (next) focusNode(next);
      return;
    }
    if (name === "ArrowUp" || name === "ArrowLeft") {
      event.preventDefault();
      const next = stepNode(selectedKey, -1);
      if (next) focusNode(next);
      return;
    }
    if (name === "Enter" || name === "F2") {
      event.preventDefault();
      startEditing(selectedKey);
      return;
    }
    if (name === "Tab") {
      event.preventDefault();
      if (event.shiftKey) {
        // Shift+Tab nests the selected node under its previous sibling, the
        // companion of the in-place editor's outdent-on-Shift+Tab.
        indent(selectedKey);
        return;
      }
      const created = addChild(selectedKey);
      if (created) startEditing(created);
      return;
    }
    if (name === "Delete" || name === "Backspace") {
      event.preventDefault();
      removeSubtree(selectedKey);
      return;
    }
    if (name === " ") {
      event.preventDefault();
      toggleCollapse(selectedKey);
    }
  }

  // ------------------------------------------------------------------ toolbar
  const toolbar = document.createElement("div");
  toolbar.className = "wv-mindmap-tools";

  function toolButton(label, handler) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "wv-temp-button wv-mindmap-tool";
    button.textContent = label;
    button.addEventListener("click", handler);
    toolbar.appendChild(button);
    return button;
  }

  const branchKeys = () => [...walkModel(model)].filter(node => node.children.length).map(node => node.key);

  toolButton("全部展开", () => {
    if (!collapsed.size) return;
    if (editor) stopEditing({ commit: true });
    collapsed.clear();
    renderCanvas();
  });

  toolButton("全部折叠", () => {
    const branches = branchKeys();
    if (!branches.length || collapsed.size === branches.length) return;
    if (editor) stopEditing({ commit: true });
    collapsed.clear();
    for (const key of branches) collapsed.add(key);
    renderCanvas();
  });

  toolButton("＋子节点", () => {
    const created = addChild(selectedKey);
    if (created) startEditing(created);
  });

  toolButton("＋同级", () => {
    const created = addSibling(selectedKey);
    if (created) startEditing(created);
  });

  toolButton("删除节点", () => removeSubtree(selectedKey));
  toolButton("上移", () => moveSibling(selectedKey, -1));
  toolButton("下移", () => moveSibling(selectedKey, 1));
  toolButton("撤销", () => undo());

  const search = document.createElement("input");
  search.type = "search";
  search.className = "wv-mindmap-search";
  search.placeholder = "查找节点";
  search.setAttribute("aria-label", "查找节点");
  search.addEventListener("input", () => {
    searchIndex = -1;
  });
  search.addEventListener("keydown", event => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const query = search.value.trim().toLowerCase();
    if (!query) return;
    const matches = orderedItems().filter(item => String(item.node.label ?? "").toLowerCase().includes(query));
    if (!matches.length) return;
    searchIndex = (searchIndex + 1) % matches.length;
    const key = keyOfNode(matches[searchIndex].node);
    focusNode(key);
    startEditing(key);
  });
  toolbar.appendChild(search);

  function maxDepth() {
    let deepest = 0;
    const visit = (list, depth) => {
      for (const node of list) {
        deepest = Math.max(deepest, depth);
        visit(node.children, depth + 1);
      }
    };
    visit(model, 0);
    return deepest;
  }

  function collectNodes() {
    const out = [];
    const visit = (list, depth) => {
      for (const node of list) {
        out.push({ id: String(node.id ?? ""), label: String(node.label ?? ""), depth });
        // Folded branches stay part of the proposal: folding is view-only.
        visit(node.children, depth + 1);
      }
    };
    visit(model, 0);
    return out;
  }

  renderCanvas();
  stage.addEventListener("keydown", handleStageKeyDown);

  if (typeof ResizeObserver === "function") {
    observer = new ResizeObserver(() => positionEditor());
    observer.observe(stage);
  }
  window.addEventListener("resize", positionEditor);

  return {
    dom: wrap,
    toolbar,
    title: "编辑思维导图",
    focus() {
      stage.focus();
    },
    validate() {
      if (!model.length) return "思维导图至少需要一个节点。";
      if ([...walkModel(model)].length > 500) return "节点数量过多：最多 500 个。";
      for (const node of walkModel(model)) {
        if (!String(node.label ?? "").trim()) return "节点文字不能为空：请补全后再提交。";
      }
      if (maxDepth() > 12) return "层级过深：最多 12 层。";
      return true;
    },
    handleKeyDown(event) {
      // An in-place label edit owns Esc: the edit is cancelled, the view stays.
      if (event.key === "Escape" && editor) return true;
      return false;
    },
    dispose() {
      observer?.disconnect();
      observer = null;
      window.removeEventListener("resize", positionEditor);
      editor = null;
      editingKey = "";
      rendered = null;
    },
    collect() {
      return {
        type: "mindmap.apply",
        data: {
          nodes: collectNodes(),
        },
      };
    },
  };
}

// Read-only projection shared with the official preview; no TempView or CM interaction.
export function createReadOnlyMindmap(data) {
  return buildMindmap(data);
}

export function registerMindmapRenderer(registry) {
  registry.register("mindmap", {
    placement: "block",
    create: buildMindmap,
    createTemp: buildTempMindmap,
  });
}
