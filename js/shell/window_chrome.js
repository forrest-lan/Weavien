/** Bind the HTML title bar only when the native host supports it. */
export async function installWindowChrome({ runtime, hasUnsavedChanges, setStatus }) {
  const header = document.getElementById("app-header");
  const controls = document.getElementById("window-controls");
  const transport = window.chrome?.webview;
  if (!header || !controls || !runtime.available || !transport?.postMessage) return;
  const enabled = await runtime.call("window_chrome", "enable");
  if (!enabled?.ok) return;
  controls.hidden = false;
  header.classList.add("integrated-titlebar");

  const maximize = controls.querySelector('[data-window-action="toggle-maximize"]');
  function displayState(state) {
    if (!state?.ok) return;
    header.classList.toggle("window-maximized", Boolean(state.maximized));
    const label = state.maximized ? "还原窗口" : "最大化";
    maximize.setAttribute("aria-label", label);
    maximize.title = label;
    maximize.textContent = state.maximized ? "❐" : "□";
  }
  displayState(enabled);
  let stateTimer;
  let closing = false;
  window.addEventListener("resize", () => {
    if (closing) return;
    clearTimeout(stateTimer);
    stateTimer = setTimeout(() => {
      void runtime.call("window_chrome", "state").then(displayState).catch(console.error);
    }, 80);
  });

  function send(action) {
    if (closing) return;
    void runtime.call("window_chrome", action).then(result => {
      if (!result?.ok && action !== "drag") setStatus(result?.error || "窗口操作失败");
    }).catch(error => setStatus(error.message || "窗口操作失败"));
  }
  async function closeWindow() {
    if (closing || (hasUnsavedChanges() && !window.confirm("有未保存的修改。确定关闭窗口？"))) return;
    closing = true;
    clearTimeout(stateTimer);
    runtime.stop();
    try {
      await runtime.drain();
      // One-way message: closing the control must not trigger a bridge reply.
      transport.postMessage(["pywebviewEventHandler",
        '{"nodeId":"weavien-native-close","event":{"type":"close"}}', "weavien-native-close"]);
    } finally {
      // A native FormClosing handler can veto the close.
      setTimeout(() => { closing = false; runtime.startPolling(); }, 750);
    }
  }

  controls.addEventListener("click", event => {
    const action = event.target.closest("button")?.dataset.windowAction;
    if (action === "close") {
      void closeWindow().catch(error => setStatus(error.message || "窗口操作失败"));
    } else if (action) send(action);
  });

  const resizeEdge = document.createElement("div");
  resizeEdge.className = "window-top-resize";
  resizeEdge.setAttribute("aria-hidden", "true");
  header.appendChild(resizeEdge);
  resizeEdge.addEventListener("pointerdown", event => {
    if (event.button !== 0) return;
    event.stopPropagation();
    event.preventDefault();
    send("resize-top");
  });

  const isDragArea = target => !target.closest("button, nav, a, input, select, textarea, #window-controls");
  let start = null;
  header.addEventListener("pointerdown", event => {
    if (event.button === 0 && isDragArea(event.target)) {
      start = { x: event.clientX, y: event.clientY };
    }
  });
  window.addEventListener("pointerup", () => { start = null; });
  window.addEventListener("pointercancel", () => { start = null; });
  window.addEventListener("pointermove", event => {
    if (!start || !(event.buttons & 1)) return;
    if (Math.hypot(event.clientX - start.x, event.clientY - start.y) < 4) return;
    start = null;
    send("drag");
  });
  header.addEventListener("dblclick", event => {
    if (event.button === 0 && isDragArea(event.target)) send("toggle-maximize");
  });
}
