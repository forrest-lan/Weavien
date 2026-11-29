/**
 * Pane resizer — shell chrome only.
 *
 * A resizer owns one CSS length that the layout already reads. It never touches
 * editor geometry, CodeMirror internals or document Source: the workspace simply
 * re-resolves its own container size, exactly as it does when a dock is toggled.
 */

function clamp(value, min, max) {
  const low = Number.isFinite(min) ? min : 0;
  const high = Number.isFinite(max) && max > low ? max : Number.MAX_SAFE_INTEGER;
  return Math.max(low, Math.min(high, value));
}

export function createPaneResizer({
  target,
  side = "right",
  cssVariable,
  cssVariableHost = null,
  defaultWidth = 280,
  min = 180,
  max = 720,
  maxRatio = 0.5,
  settingsPath = null,
  runtime = null,
  isEnabled = null,
  onWidth = null,
}) {
  if (!target) return null;
  const container = target.parentElement;
  if (!container) return null;
  const varHost = cssVariableHost || container;

  const handle = document.createElement("div");
  handle.className = `pane-resizer pane-resizer-${side}`;
  if (target.id === "ai-panel") handle.classList.add("pane-resizer-ai");
  handle.setAttribute("role", "separator");
  handle.setAttribute("aria-orientation", "vertical");
  handle.tabIndex = -1;
  handle.title = "拖动调整宽度 · 双击恢复默认";
  if (side === "right") target.after(handle);
  else target.before(handle);

  let width = Number(defaultWidth) || 280;
  let drag = null;

  function limit() {
    if (typeof maxRatio === "number" && maxRatio > 0) {
      const byRatio = Math.round(container.clientWidth * maxRatio);
      return Math.max(min, Math.min(max, byRatio));
    }
    return Math.max(min, max);
  }

  function paint() {
    // CSS consumes the same constraints as pointer/keyboard resizing.
    varHost.style.setProperty(`${cssVariable}-min`, `${min}px`);
    varHost.style.setProperty(`${cssVariable}-max`, `${max}px`);
    varHost.style.setProperty(`${cssVariable}-ratio`, `${maxRatio * 100}%`);
    varHost.style.setProperty(cssVariable, `${Math.round(width)}px`);
    onWidth?.(width);
  }

  function apply(next, { persist = false } = {}) {
    width = clamp(Number(next) || defaultWidth, min, limit());
    paint();
    if (persist && settingsPath && runtime?.available) {
      void runtime.call("settings_set", settingsPath, Math.round(width));
    }
  }

  function enabled() {
    if (target.hidden || target.classList.contains("collapsed")) return false;
    return isEnabled ? Boolean(isEnabled()) : true;
  }

  function onPointerDown(event) {
    if (!enabled() || event.button !== 0) return;
    event.preventDefault();
    drag = { x: event.clientX, start: target.getBoundingClientRect().width };
    handle.classList.add("dragging");
    handle.setPointerCapture?.(event.pointerId);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp, { once: true });
  }

  function onPointerMove(event) {
    if (!drag) return;
    const delta = side === "right" ? event.clientX - drag.x : drag.x - event.clientX;
    apply(drag.start + delta);
  }

  function onPointerUp() {
    drag = null;
    handle.classList.remove("dragging");
    window.removeEventListener("pointermove", onPointerMove);
    if (settingsPath && runtime?.available) {
      void runtime.call("settings_set", settingsPath, Math.round(width));
    }
  }

  handle.addEventListener("pointerdown", onPointerDown);
  handle.addEventListener("dblclick", () => apply(defaultWidth, { persist: true }));
  // Keyboard parity: a separator that can be dragged should be nudgeable too.
  handle.addEventListener("keydown", event => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const step = event.shiftKey ? 40 : 12;
    const delta = event.key === "ArrowRight" ? step : -step;
    apply(width + (side === "right" ? delta : -delta), { persist: true });
  });

  async function restore() {
    if (!settingsPath || !runtime?.available) {
      paint();
      return width;
    }
    const stored = await runtime.call("settings_get", settingsPath);
    const value = Number(stored);
    width = Number.isFinite(value) && value > 0 ? value : Number(defaultWidth);
    paint();
    return width;
  }

  paint();
  return Object.freeze({
    element: handle,
    apply,
    restore,
    get width() { return width; },
    sync: paint,
    destroy() {
      handle.remove();
      window.removeEventListener("pointermove", onPointerMove);
    },
  });
}

/**
 * Document configuration composition.
 *
 * Shell declares document-level display intent through editor.config. CodeMirror
 * owns resolution and measurement; Shell mirrors only the normalized container
 * result to its passive paper surface and never reaches into CM internals.
 *
 * Container fit is part of that backend resolution: the editor adapter measures
 * its own host element and clamps the text surface into the container it
 * actually has. Shell therefore declares intent once and owns no viewport
 * subscription, no measurement and no second geometry model. The paper surface
 * stays a purely passive CSS surface drawn with the same container rule
 * (`min(paper-width, 100% - 2 * side-gap)`), so it tracks the container without
 * being told to.
 */
export const DEFAULT_DOCUMENT_CONFIG = Object.freeze({
  layout: Object.freeze({
    container: Object.freeze({
      maxWidth: 1020,
      sideGap: 48,
      topGap: 0,
      bottomGap: 0,
      responsive: true,
    }),
    content: Object.freeze({
      preferredWidth: 940,
      maxWidth: 940,
      paddingTop: 72,
      paddingRight: 140,
      paddingBottom: 160,
      paddingLeft: 140,
      align: "center",
      minSideInset: 32,
      responsiveInsetRatio: 0.14,
    }),
  }),
  typography: Object.freeze({
    fontSize: 16,
    lineHeight: 1.86,
  }),
  paint: Object.freeze({
    activeLineBackground: "rgba(58, 64, 72, .018)",
  }),
});

export function applyDocumentLayout({ workspace, editor, config = DEFAULT_DOCUMENT_CONFIG } = {}) {
  const resolved = editor?.config?.apply?.(config) || null;
  const container = resolved?.layout?.container || config.layout?.container || {};
  if (workspace) {
    workspace.style.setProperty("--wv-paper-width", `${container.maxWidth ?? 1020}px`);
    workspace.style.setProperty("--wv-paper-side-gap", `${container.sideGap ?? 48}px`);
    workspace.style.setProperty("--wv-paper-top-gap", `${container.topGap ?? 0}px`);
    workspace.style.setProperty("--wv-paper-bottom-gap", `${container.bottomGap ?? 0}px`);
  }
  return resolved;
}
