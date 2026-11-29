import { cachedMathML } from "./math_renderer.js";

function normalizeTable(data) {
  const headers = Array.isArray(data?.headers) ? data.headers.map(value => String(value ?? "")) : [];
  const rows = Array.isArray(data?.rows)
    ? data.rows.map(row => Array.isArray(row) ? row.map(value => String(value ?? "")) : [])
    : [];
  const rawAlignments = Array.isArray(data?.alignments) ? data.alignments : [];
  const alignments = headers.map((_header, index) => {
    const value = String(rawAlignments[index] ?? "none");
    return ["left", "center", "right"].includes(value) ? value : "none";
  });
  return { headers, rows, alignments };
}

function alignStyle(value) {
  return value === "left" || value === "center" || value === "right" ? value : "";
}

function buildReadOnlyTable(data) {
  const model = normalizeTable(data);
  const wrap = document.createElement("div");
  wrap.className = "wv-table-view";

  const table = document.createElement("table");
  table.className = "wv-table";

  const thead = document.createElement("thead");
  const headerRow = document.createElement("tr");
  model.headers.forEach((value, column) => {
    const th = document.createElement("th");
    if (Array.isArray(data?.headerInlines?.[column]) && data.headerInlines[column].length) {
      appendInlineContent(th, data.headerInlines[column]);
    } else th.textContent = value;
    const align = alignStyle(model.alignments[column]);
    if (align) th.style.textAlign = align;
    headerRow.appendChild(th);
  });
  thead.appendChild(headerRow);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  model.rows.forEach((row, rowIndex) => {
    const tr = document.createElement("tr");
    model.headers.forEach((_header, column) => {
      const td = document.createElement("td");
      if (Array.isArray(data?.rowInlines?.[rowIndex]?.[column]) && data.rowInlines[rowIndex][column].length) {
        appendInlineContent(td, data.rowInlines[rowIndex][column]);
      } else td.textContent = row[column] ?? "";
      const align = alignStyle(model.alignments[column]);
      if (align) td.style.textAlign = align;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  wrap.appendChild(table);
  return wrap;
}

function makeRow(columns) {
  return Array.from({ length: columns }, () => "");
}

// Alpha14.8.41: Table TempView v2.
//
// The transient editor is an accessory of the document block, not a second page:
// it keeps the rendered table's typography, borders and column measure, adds a
// quiet structure gutter, and follows the habits authors already have from
// spreadsheets and outline editors (Tab/Enter grid motion, Tab-at-the-end row
// growth, edge structure handles and existing transient structure history).
// Everything below remains transient UI. The only document fact it emits is the
// existing `table.apply` proposal.

function buildTempTable(data) {
  const model = normalizeTable(data);

  const wrap = document.createElement("div");
  wrap.className = "wv-table-temp";

  const scroll = document.createElement("div");
  scroll.className = "wv-table-temp-scroll";
  const table = document.createElement("table");
  table.className = "wv-table wv-table-editor";
  const thead = document.createElement("thead");
  const trHead = document.createElement("tr");
  trHead.className = "wv-table-editor-head";
  const tbody = document.createElement("tbody");
  thead.appendChild(trHead);
  table.append(thead, tbody);
  scroll.appendChild(table);
  wrap.appendChild(scroll);

  let headerInputs = [];
  let rowInputs = [];
  let activeRow = model.rows.length ? 0 : -1;
  let activeColumn = 0;
  let selectionAnchor = null;
  let dragPoint = null;
  let lastCellMouseDown = 0;
  let typing = false;
  let editSnapshot = null;
  let history = [];
  let future = [];
  let menu = null;
  const listeners = [];
  const measureByInput = new WeakMap();
  const composingInputs = new WeakSet();

  function notify() {
    for (const listener of listeners) listener();
  }

  function clampRow(row) {
    const total = model.rows.length;
    if (!total) return -1;
    const value = Number.isInteger(row) ? row : (Number.isInteger(activeRow) ? activeRow : 0);
    return value < 0 ? -1 : Math.min(value, total - 1);
  }

  function clampColumn(column) {
    const total = model.headers.length;
    if (!total) return 0;
    const value = Number.isInteger(column) ? column : (Number.isInteger(activeColumn) ? activeColumn : 0);
    return Math.max(0, Math.min(value, total - 1));
  }

  function cellInput(row, column) {
    if (column < 0 || column >= model.headers.length) return null;
    if (row < 0) return headerInputs[column] ?? null;
    return rowInputs[row]?.[column] ?? null;
  }

  function rowIndexOf(cell) {
    const value = cell?.closest?.("tr")?.dataset?.rowIndex;
    return value === undefined ? -1 : Number(value);
  }

  function syncModelFromInputs() {
    if (headerInputs.length) model.headers = headerInputs.map(input => input.value);
    if (rowInputs.length || model.rows.length === 0) {
      model.rows = rowInputs.map(inputs => inputs.map(input => input.value));
    }
  }

  function snapshot() {
    return {
      headers: [...model.headers],
      alignments: [...model.alignments],
      rows: model.rows.map(row => [...row]),
      row: activeRow,
      column: activeColumn,
    };
  }

  function pushHistory() {
    history.push(snapshot());
    if (history.length > 80) history.shift();
    future = [];
  }

  function applySnapshot(entry) {
    if (!entry) return;
    model.headers = [...entry.headers];
    model.alignments = [...entry.alignments];
    model.rows = entry.rows.map(row => [...row]);
    selectionAnchor = null;
    renderTable({ focusRow: entry.row, focusColumn: entry.column });
  }

  function undo() {
    syncModelFromInputs();
    if (!history.length) return;
    future.push(snapshot());
    applySnapshot(history.pop());
  }

  function redo() {
    syncModelFromInputs();
    if (!future.length) return;
    history.push(snapshot());
    applySnapshot(future.pop());
  }

  function rangeRect() {
    if (!selectionAnchor) return null;
    if (selectionAnchor.row === activeRow && selectionAnchor.column === activeColumn) return null;
    return {
      top: Math.min(selectionAnchor.row, activeRow),
      bottom: Math.max(selectionAnchor.row, activeRow),
      left: Math.min(selectionAnchor.column, activeColumn),
      right: Math.max(selectionAnchor.column, activeColumn),
    };
  }

  function activate(row, column, { extend = false } = {}) {
    const nextRow = clampRow(row);
    const nextColumn = clampColumn(column);
    if (extend) {
      if (!selectionAnchor) selectionAnchor = { row: activeRow, column: activeColumn };
    } else {
      selectionAnchor = null;
    }
    activeRow = nextRow;
    activeColumn = nextColumn;
    refreshActiveClasses();
  }

  function insertColumn(index) {
    model.headers.splice(index, 0, "");
    model.alignments.splice(index, 0, "none");
    model.rows = model.rows.map(row => {
      const next = [...row];
      next.splice(index, 0, "");
      return next;
    });
  }

  function insertRow(index) {
    syncModelFromInputs();
    const target = Math.min(Math.max(index, 0), model.rows.length);
    pushHistory();
    model.rows.splice(target, 0, makeRow(model.headers.length));
    notify();
    renderTable({ focusRow: target, focusColumn: activeColumn });
  }

  function appendRow() {
    syncModelFromInputs();
    pushHistory();
    model.rows.push(makeRow(model.headers.length));
    notify();
    renderTable({ focusRow: model.rows.length - 1, focusColumn: activeColumn });
  }

  function appendRowAt(column) {
    syncModelFromInputs();
    pushHistory();
    model.rows.push(makeRow(model.headers.length));
    notify();
    renderTable({ focusRow: model.rows.length - 1, focusColumn: column });
  }

  function deleteRow(index) {
    syncModelFromInputs();
    if (index < 0 || index >= model.rows.length) return;
    pushHistory();
    model.rows.splice(index, 1);
    notify();
    const nextRow = model.rows.length ? Math.min(index, model.rows.length - 1) : -1;
    renderTable({ focusRow: nextRow, focusColumn: activeColumn });
  }

  function moveRow(index, delta) {
    syncModelFromInputs();
    const target = index + delta;
    if (index < 0 || target < 0 || target >= model.rows.length) return;
    pushHistory();
    const [row] = model.rows.splice(index, 1);
    model.rows.splice(target, 0, row);
    notify();
    renderTable({ focusRow: target, focusColumn: activeColumn });
  }

  function addColumnAt(index) {
    syncModelFromInputs();
    const total = model.headers.length;
    const target = Math.min(Math.max(index, 0), total);
    pushHistory();
    insertColumn(target);
    notify();
    renderTable({ focusRow: activeRow, focusColumn: target });
  }

  function deleteColumn(index) {
    syncModelFromInputs();
    if (model.headers.length <= 1 || index < 0 || index >= model.headers.length) return;
    pushHistory();
    model.headers.splice(index, 1);
    model.alignments.splice(index, 1);
    model.rows = model.rows.map(row => {
      const next = [...row];
      next.splice(index, 1);
      return next;
    });
    notify();
    renderTable({ focusRow: activeRow, focusColumn: Math.min(index, model.headers.length - 1) });
  }

  function moveColumn(index, delta) {
    syncModelFromInputs();
    const target = index + delta;
    if (index < 0 || target < 0 || target >= model.headers.length) return;
    pushHistory();
    const [header] = model.headers.splice(index, 1);
    model.headers.splice(target, 0, header);
    const [alignment] = model.alignments.splice(index, 1);
    model.alignments.splice(target, 0, alignment);
    model.rows = model.rows.map(row => {
      const next = [...row];
      const [cell] = next.splice(index, 1);
      next.splice(target, 0, cell);
      return next;
    });
    notify();
    renderTable({ focusRow: activeRow, focusColumn: target });
  }

  function setColumnAlignment(column, value) {
    if (column < 0 || column >= model.headers.length) return;
    syncModelFromInputs();
    if (String(model.alignments[column] ?? "none") === value) return;
    pushHistory();
    model.alignments[column] = value;
    notify();
    renderTable({ focusRow: activeRow, focusColumn: column });
  }

  function clearRange() {
    const rect = rangeRect();
    if (!rect) return;
    syncModelFromInputs();
    pushHistory();
    for (let row = rect.top; row <= rect.bottom; row += 1) {
      for (let column = rect.left; column <= rect.right; column += 1) {
        if (row < 0) model.headers[column] = "";
        else if (model.rows[row]) model.rows[row][column] = "";
      }
    }
    selectionAnchor = null;
    notify();
    renderTable({ focusRow: activeRow, focusColumn: activeColumn });
  }

  function closeMenu() {
    if (!menu) return;
    menu.remove();
    menu = null;
    document.removeEventListener("pointerdown", onMenuPointerDown, true);
    window.removeEventListener("resize", closeMenu);
    window.removeEventListener("scroll", closeMenu, true);
  }

  function onMenuPointerDown(event) {
    if (menu && !menu.contains(event.target)) closeMenu();
  }

  function openEdgeMenu(anchor, items) {
    closeMenu();
    if (!anchor || typeof anchor.getBoundingClientRect !== "function") return;
    const panel = document.createElement("div");
    panel.className = "wv-table-edge-menu";
    panel.setAttribute("role", "menu");
    for (const item of items) {
      if (!item) {
        const separator = document.createElement("div");
        separator.className = "wv-table-edge-menu-separator";
        panel.appendChild(separator);
        continue;
      }
      const button = document.createElement("button");
      button.type = "button";
      button.className = "wv-table-edge-menu-item";
      button.setAttribute("role", "menuitem");
      if (item.danger) button.classList.add("is-danger");
      if (item.checked) button.classList.add("is-checked");
      if (item.disabled) button.disabled = true;
      const label = document.createElement("span");
      label.className = "wv-table-edge-menu-label";
      label.textContent = String(item.label ?? "");
      button.appendChild(label);
      if (item.key) {
        const shortcut = document.createElement("span");
        shortcut.className = "wv-table-edge-menu-key";
        shortcut.textContent = String(item.key);
        button.appendChild(shortcut);
      }
      button.addEventListener("click", () => {
        closeMenu();
        item.run?.();
      });
      panel.appendChild(button);
    }
    panel.style.visibility = "hidden";
    panel.style.left = "0px";
    panel.style.top = "0px";
    document.body.appendChild(panel);
    const anchorRect = anchor.getBoundingClientRect();
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    let left = anchorRect.left;
    let top = anchorRect.bottom + 4;
    if (left + width > window.innerWidth - 8) left = Math.max(8, window.innerWidth - 8 - width);
    if (top + height > window.innerHeight - 8) top = Math.max(8, anchorRect.top - height - 4);
    panel.style.left = `${Math.round(left)}px`;
    panel.style.top = `${Math.round(top)}px`;
    panel.style.visibility = "";
    menu = panel;
    document.addEventListener("pointerdown", onMenuPointerDown, true);
    window.addEventListener("resize", closeMenu);
    window.addEventListener("scroll", closeMenu, true);
  }

  function openRowMenu(anchor, row) {
    const has = row >= 0 && row < model.rows.length;
    openEdgeMenu(anchor, [
      { label: "在上方插入行", run: () => insertRow(row), disabled: !has },
      { label: "在下方插入行", run: () => insertRow(row + 1), disabled: !has },
      null,
      { label: "上移当前行", key: "Alt+↑", run: () => moveRow(row, -1), disabled: !has || row === 0 },
      { label: "下移当前行", key: "Alt+↓", run: () => moveRow(row, 1), disabled: !has || row >= model.rows.length - 1 },
      null,
      { label: "删除当前行", run: () => deleteRow(row), disabled: !has, danger: true },
      null,
      { label: "在末尾添加行", run: () => appendRow() },
    ]);
  }

  function openColumnMenu(anchor, column) {
    const has = column >= 0 && column < model.headers.length;
    const current = has ? String(model.alignments[column] ?? "none") : "none";
    const alignItem = (value, label) => ({
      label: `对齐：${label}`,
      checked: current === value,
      disabled: !has,
      run: () => setColumnAlignment(column, value),
    });
    openEdgeMenu(anchor, [
      { label: "在左侧插入列", run: () => addColumnAt(column), disabled: !has },
      { label: "在右侧插入列", run: () => addColumnAt(column + 1), disabled: !has },
      null,
      { label: "左移当前列", key: "Alt+←", run: () => moveColumn(column, -1), disabled: !has || column === 0 },
      { label: "右移当前列", key: "Alt+→", run: () => moveColumn(column, 1), disabled: !has || column >= model.headers.length - 1 },
      null,
      alignItem("none", "默认"),
      alignItem("left", "左"),
      alignItem("center", "居中"),
      alignItem("right", "右"),
      null,
      {
        label: "删除当前列",
        run: () => deleteColumn(column),
        disabled: !has || model.headers.length <= 1,
        danger: true,
      },
      null,
      { label: "在末尾添加列", run: () => addColumnAt(model.headers.length) },
    ]);
  }

  function moveTo(rowDelta, columnDelta, caretMode) {
    // Read live controls before renderTable replaces them with model values.
    syncModelFromInputs();
    selectionAnchor = null;
    const totalRows = model.rows.length;
    let row = activeRow;
    let column = activeColumn + columnDelta;
    if (columnDelta !== 0) {
      if (column >= model.headers.length) {
        column = 0;
        row += 1;
      } else if (column < 0) {
        column = model.headers.length - 1;
        row -= 1;
      }
      if (row >= totalRows) {
        appendRowAt(column);
        return;
      }
      if (row < -1) {
        row = -1;
        column = 0;
      }
    } else {
      row += rowDelta;
      if (row >= totalRows) {
        appendRowAt(activeColumn);
        return;
      }
      if (row < -1) row = -1;
    }
    renderTable({
      focusRow: row,
      focusColumn: Math.max(0, Math.min(column, model.headers.length - 1)),
      caret: caretMode,
    });
  }

  function handleCellKeyDown(event) {
    if (event.isComposing || event.keyCode === 229 || composingInputs.has(event.currentTarget)) return;
    const input = event.currentTarget;
    const key = event.key;
    const meta = event.ctrlKey || event.metaKey;
    const shift = event.shiftKey;
    const start = input.selectionStart ?? 0;
    const end = input.selectionEnd ?? start;
    const length = input.value.length;

    if (meta && !event.altKey) {
      const lower = key.toLowerCase();
      if (lower === "z" && !shift) {
        if (typing) return;
        event.preventDefault();
        undo();
        return;
      }
      if (lower === "y" || (lower === "z" && shift)) {
        if (typing) return;
        event.preventDefault();
        redo();
        return;
      }
      return;
    }

    if (event.altKey && (key === "ArrowUp" || key === "ArrowDown")) {
      event.preventDefault();
      moveRow(activeRow, key === "ArrowUp" ? -1 : 1);
      return;
    }
    if (event.altKey && (key === "ArrowLeft" || key === "ArrowRight")) {
      event.preventDefault();
      moveColumn(activeColumn, key === "ArrowLeft" ? -1 : 1);
      return;
    }

    if (key === "Tab") {
      event.preventDefault();
      moveTo(0, shift ? -1 : 1, "all");
      return;
    }
    if (key === "Enter") {
      if (meta) return;
      event.preventDefault();
      // The host's capture-phase hook handles the apply request. A standalone
      // renderer has no document authority: keep its current value intact.
      syncModelFromInputs();
      return;
    }
    if (key === "ArrowDown" && start === length) {
      event.preventDefault();
      moveTo(1, 0, "start");
      return;
    }
    if (key === "ArrowUp" && start === 0) {
      event.preventDefault();
      moveTo(-1, 0, "end");
      return;
    }
    if (key === "ArrowRight" && start === end && start === length) {
      event.preventDefault();
      moveTo(0, 1, "start");
      return;
    }
    if (key === "ArrowLeft" && start === end && start === 0) {
      event.preventDefault();
      moveTo(0, -1, "end");
      return;
    }
    if ((key === "Delete" || key === "Backspace") && rangeRect()) {
      event.preventDefault();
      clearRange();
      return;
    }
  }

  function bindCell(input, point, measure) {
    measureByInput.set(input, measure);
    input.addEventListener("focus", () => {
      syncModelFromInputs();
      if (Date.now() - lastCellMouseDown > 200) activate(point.row, point.column);
      editSnapshot = snapshot();
      typing = false;
    });
    input.addEventListener("input", () => {
      if (!typing && editSnapshot) {
        history.push(editSnapshot);
        if (history.length > 80) history.shift();
        future = [];
      }
      typing = true;
      const target = measureByInput.get(input);
      if (target) target.textContent = input.value;
    });
    input.addEventListener("blur", () => {
      // Removal during a structural render must not overwrite its new model
      // with controls from the old grid.
      if (input.isConnected) syncModelFromInputs();
      composingInputs.delete(input);
      typing = false;
      editSnapshot = null;
    });
    input.addEventListener("compositionstart", () => composingInputs.add(input));
    input.addEventListener("compositionend", () => composingInputs.delete(input));
    input.addEventListener("keydown", event => handleCellKeyDown(event));
  }

  function refreshActiveClasses() {
    for (const tr of tbody.querySelectorAll("tr[data-row-index]")) {
      tr.classList.toggle("is-active-row", Number(tr.dataset.rowIndex) === activeRow);
    }
    const rect = rangeRect();
    for (const cell of table.querySelectorAll("[data-column-index]")) {
      const column = Number(cell.dataset.columnIndex);
      cell.classList.toggle("is-active-column", column === activeColumn);
      const row = rowIndexOf(cell);
      const selected = Boolean(rect)
        && row >= rect.top && row <= rect.bottom
        && column >= rect.left && column <= rect.right;
      cell.classList.toggle("is-range", selected);
    }
  }

  function renderTable({ focusRow = activeRow, focusColumn = activeColumn, caret = "all", focus = true } = {}) {
    trHead.replaceChildren();
    tbody.replaceChildren();
    headerInputs = [];
    rowInputs = [];

    const corner = document.createElement("th");
    corner.className = "wv-table-gutter-cell";
    trHead.appendChild(corner);

    model.headers.forEach((value, column) => {
      const th = document.createElement("th");
      th.dataset.columnIndex = String(column);
      const box = document.createElement("span");
      box.className = "wv-table-cell";
      const measure = document.createElement("span");
      measure.className = "wv-table-cell-measure";
      measure.textContent = value;
      const input = document.createElement("input");
      input.className = "wv-table-cell-input is-header";
      input.value = value;
      input.setAttribute("aria-label", `表头 ${column + 1}`);
      const align = alignStyle(model.alignments[column]);
      if (align) {
        input.style.textAlign = align;
        measure.style.textAlign = align;
      }
      bindCell(input, { row: -1, column }, measure);
      const handle = document.createElement("button");
      handle.type = "button";
      handle.className = "wv-table-col-handle";
      handle.textContent = "▾";
      handle.title = "列操作";
      handle.setAttribute("aria-label", `第 ${column + 1} 列操作`);
      handle.addEventListener("click", () => {
        activate(-1, column);
        openColumnMenu(handle, column);
      });
      box.append(measure, input, handle);
      th.appendChild(box);
      trHead.appendChild(th);
      headerInputs.push(input);
    });

    model.rows.forEach((row, rowIndex) => {
      const tr = document.createElement("tr");
      tr.dataset.rowIndex = String(rowIndex);

      const gutter = document.createElement("td");
      gutter.className = "wv-table-gutter-cell";
      const rowHandle = document.createElement("button");
      rowHandle.type = "button";
      rowHandle.className = "wv-table-row-handle";
      rowHandle.textContent = "⋮";
      rowHandle.title = "行操作";
      rowHandle.setAttribute("aria-label", `第 ${rowIndex + 1} 行操作`);
      rowHandle.addEventListener("click", () => {
        activate(rowIndex, activeColumn);
        openRowMenu(rowHandle, rowIndex);
      });
      gutter.appendChild(rowHandle);
      tr.appendChild(gutter);

      const inputs = [];
      model.headers.forEach((_header, column) => {
        const td = document.createElement("td");
        td.dataset.columnIndex = String(column);
        const box = document.createElement("span");
        box.className = "wv-table-cell";
        const measure = document.createElement("span");
        measure.className = "wv-table-cell-measure";
        measure.textContent = row[column] ?? "";
        const input = document.createElement("input");
        input.className = "wv-table-cell-input";
        input.value = row[column] ?? "";
        input.setAttribute("aria-label", `第 ${rowIndex + 1} 行，第 ${column + 1} 列`);
        const align = alignStyle(model.alignments[column]);
        if (align) {
          input.style.textAlign = align;
          measure.style.textAlign = align;
        }
        bindCell(input, { row: rowIndex, column }, measure);
        box.append(measure, input);
        td.appendChild(box);
        tr.appendChild(td);
        inputs.push(input);
      });

      rowInputs.push(inputs);
      tbody.appendChild(tr);
    });

    const requestedRow = Number.isInteger(focusRow) ? focusRow : activeRow;
    if (!model.rows.length) activeRow = -1;
    else if (requestedRow < 0) activeRow = -1;
    else activeRow = Math.min(requestedRow, model.rows.length - 1);

    const requestedColumn = Number.isInteger(focusColumn) ? focusColumn : activeColumn;
    activeColumn = clampColumn(requestedColumn);

    refreshActiveClasses();

    if (!focus) return;
    const input = cellInput(activeRow, activeColumn);
    computeFocus(input, caret);
  }

  function computeFocus(input, caret) {
    if (!input) return;
    queueMicrotask(() => {
      if (!input.isConnected) return;
      input.focus();
      const length = input.value.length;
      if (caret === "end") {
        input.selectionStart = length;
        input.selectionEnd = length;
      } else if (caret === "start") {
        input.selectionStart = 0;
        input.selectionEnd = 0;
      } else {
        input.select();
      }
    });
  }

  table.addEventListener("mousedown", event => {
    // Right clicks belong to the focused native input, never grid activation.
    if (event.button !== 0) return;
    const cell = event.target?.closest?.("[data-column-index]");
    if (!cell || !table.contains(cell)) return;
    const point = { row: rowIndexOf(cell), column: Number(cell.dataset.columnIndex) };
    if (event.shiftKey) {
      lastCellMouseDown = Date.now();
      activate(point.row, point.column, { extend: true });
      dragPoint = null;
      return;
    }
    lastCellMouseDown = Date.now();
    dragPoint = { ...point, moved: false };
  });

  table.addEventListener("mousemove", event => {
    if (!dragPoint || (event.buttons & 1) === 0) return;
    const cell = document.elementFromPoint(event.clientX, event.clientY)?.closest?.("[data-column-index]");
    if (!cell || !table.contains(cell)) return;
    const point = { row: rowIndexOf(cell), column: Number(cell.dataset.columnIndex) };
    if (point.row === dragPoint.row && point.column === dragPoint.column) return;
    if (!dragPoint.moved) {
      dragPoint.moved = true;
      table.classList.add("is-selecting");
      window.getSelection()?.removeAllRanges();
    }
    if (!selectionAnchor) selectionAnchor = { row: dragPoint.row, column: dragPoint.column };
    activeRow = point.row;
    activeColumn = point.column;
    refreshActiveClasses();
  });

  function endDrag() {
    if (!dragPoint) return;
    dragPoint = null;
    table.classList.remove("is-selecting");
  }

  document.addEventListener("mouseup", endDrag);

  renderTable({ focusRow: activeRow, focusColumn: activeColumn, focus: false });

  return {
    dom: wrap,
    title: "编辑表格",
    focus() {
      computeFocus(cellInput(activeRow, activeColumn), "end");
    },
    subscribe(listener) {
      if (typeof listener !== "function") return () => {};
      listeners.push(listener);
      return () => {
        const index = listeners.indexOf(listener);
        if (index >= 0) listeners.splice(index, 1);
      };
    },
    handleKeyDown(event) {
      const input = event.target;
      const ownsInput = measureByInput.has(input);
      if (ownsInput && (event.isComposing || event.keyCode === 229 || composingInputs.has(input))) return true;
      if (ownsInput && event.key === "Enter" && !event.ctrlKey && !event.metaKey && !event.altKey) {
        syncModelFromInputs();
        // Public TempView interaction request; the manager owns apply/ACK.
        return "apply";
      }
      if (event.key !== "Escape") return false;
      if (menu) {
        closeMenu();
        return true;
      }
      if (rangeRect()) {
        selectionAnchor = null;
        refreshActiveClasses();
        return true;
      }
      if (ownsInput && editSnapshot) {
        const row = rowIndexOf(input);
        const column = Number(input.closest("[data-column-index]").dataset.columnIndex);
        input.value = row < 0 ? editSnapshot.headers[column] : editSnapshot.rows[row]?.[column] ?? "";
        measureByInput.get(input).textContent = input.value;
        if (typing && history.at(-1) === editSnapshot) history.pop();
        syncModelFromInputs();
        typing = false;
        editSnapshot = null;
        input.blur();
        return true;
      }
      return false;
    },
    dispose() {
      closeMenu();
      document.removeEventListener("mouseup", endDrag);
      listeners.length = 0;
      dragPoint = null;
    },
    collect() {
      syncModelFromInputs();
      return {
        type: "table.apply",
        data: {
          table: {
            headers: [...model.headers],
            rows: model.rows.map(row => [...row]),
            alignments: [...model.alignments],
          },
        },
      };
    },
  };
}

export function registerTableRenderer(registry) {
  registry.register("table", {
    placement: "block",
    create(data) { return buildReadOnlyTable(data); },
    createTemp(data) { return buildTempTable(data); },
  });
}

// Markdown-extension semantic phrasing tree, not Markdown or HTML parsing.
// Nodes carry text/children only: local cell ranges never become Source anchors.
export function appendInlineContent(parent, content) {
  const tags = { strong: "strong", emphasis: "em", strikethrough: "del", code_inline: "code", link: "a", autolink: "a" };
  for (const item of Array.isArray(content) ? content : []) {
    const tag = Object.hasOwn(tags, item?.type) ? tags[item.type] : null;
    const node = document.createElement(tag || "span");
    if (item?.type === 'math_inline') {
      node.className = 'wv-math-view wv-math-inline';
      try { node.innerHTML = cachedMathML(String(item.tex || ''), false); }
      catch { node.textContent = String(item.text || ''); }
    } else if (item?.type === "text" || item?.type === "code_inline" || !tag) {
      node.textContent = String(item?.text ?? "");
    } else {
      appendInlineContent(node, item.children);
    }
    if (tag === "a") {
      // Allow only ordinary navigation schemes, including relative URLs.
      // URL parsing also rejects obfuscated executable schemes with controls.
      try {
        const href = new URL(String(item.href ?? ""), document.baseURI);
        if (["http:", "https:", "mailto:"].includes(href.protocol)) {
          node.setAttribute("href", href.href);
          node.setAttribute("rel", "noopener noreferrer");
        }
      } catch { /* Unsafe/invalid destinations remain a visible label. */ }
      // Clicking the table retains its existing TempView edit action. Prevent
      // default navigation, without stopping the owner's click handler.
      node.addEventListener("click", event => event.preventDefault());
    }
    parent.appendChild(node);
  }
}
