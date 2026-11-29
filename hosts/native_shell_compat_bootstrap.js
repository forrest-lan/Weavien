(() => {
  "use strict";
  if (globalThis.__WEAVIEN_NATIVE_SHELL_COMPAT__) return;
  globalThis.__WEAVIEN_NATIVE_SHELL_COMPAT__ = true;
  const protocolVersion = "1.0";
  const apiReady = fetch("/host-api/config", { cache: "no-store" }).then(async response => {
    const config = await response.json();
    if (!response.ok || !config?.ok || config.version !== protocolVersion || !Array.isArray(config.endpoints)) {
      throw new Error(config?.error || "NativeShellAPI host handshake failed");
    }
    const allowed = new Set(config.endpoints);
    const api = Object.create(null);
    for (const name of allowed) {
      Object.defineProperty(api, name, { enumerable: true, value: (...args) => invoke(config, name, args) });
    }
    globalThis.pywebview = { api };
    window.dispatchEvent(new Event("pywebviewready"));
    return { config, api };
  }).catch(error => {
    console.error("[Weavien Host API]", error);
    globalThis.__WEAVIEN_HOST_API_ERROR__ = String(error?.message || error);
    return null;
  });

  let requestSequence = 0;
  async function invoke(config, method, args) {
    if (args.length > 256) return { ok: false, error: "invalid_arguments" };
    const requestId = `webview-${Date.now().toString(36)}-${(++requestSequence).toString(36)}`;
    const response = await fetch(config.api, {
      method: "POST",
      headers: { "Authorization": `Bearer ${config.token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ version: protocolVersion, method, args, request_id: requestId }),
      cache: "no-store",
    });
    let result;
    try { result = await response.json(); }
    catch { return { ok: false, error: "invalid_host_response" }; }
    if (!response.ok && !result?.error) return { ok: false, error: `host_http_${response.status}` };
    return result;
  }

  function postHost(type, payload = {}) {
    try {
      globalThis.chrome?.webview?.postMessage({
        version: protocolVersion, type,
        request_id: `page-${Date.now().toString(36)}-${(++requestSequence).toString(36)}`,
        payload,
      });
    } catch (error) { console.debug("[Weavien Host event]", type, error); }
  }
  const seenAIRequests = new Set();
  window.addEventListener("weavien:host-ai-open-result", event => {
    const detail = event.detail || {};
    postHost("ai.entry.result", {
      ref_request_id: String(detail.request_id || "").slice(0, 96),
      source: String(detail.source || "unknown").slice(0, 32),
      command: "ai.open",
      initial_visible: Boolean(detail.initial_visible),
      final_visible: Boolean(detail.final_visible),
      duration_ms: Math.max(0, Math.round(Number(detail.duration_ms) || 0)),
      duplicate: Boolean(detail.duplicate),
      outcome: String(detail.outcome || "unknown").slice(0, 32),
    });
  });

  // The native host queues commands until the application has finished its
  // asynchronous bootstrap. DOMContentLoaded only means the shell exists;
  // it does not mean the AI/menu handlers in main.js are ready yet.
  window.addEventListener("weavien:frontend-ready", () => {
    postHost("frontend.ready", { host: "winforms-webview2", protocol: protocolVersion });
  }, { once: true });

  function clickSelector(selector) {
    const element = document.querySelector(selector);
    if (element instanceof HTMLElement) element.click();
  }

  globalThis.chrome?.webview?.addEventListener("message", event => {
    const message = event.data;
    if (!message || message.version !== protocolVersion) return;
    const payload = message.payload || {};
    if (message.type === "menu.command") {
      const command = String(payload.command || "");
      if (command === "sidebar") clickSelector("#toggle-sidebar-btn");
      else if (command === "daily") clickSelector("#open-daily-workbench");
      else {
        const key = command.split(":", 1)[0];
        if (["file", "edit", "format", "official", "help"].includes(key)) {
          clickSelector(`#app-menu [data-menu="${key}"]`);
        }
      }
    } else if (message.type === "ai.open") {
      const requestId = String(message.request_id || "");
      const duplicate = seenAIRequests.has(requestId);
      if (!duplicate && requestId) {
        seenAIRequests.add(requestId);
        if (seenAIRequests.size > 512) seenAIRequests.delete(seenAIRequests.values().next().value);
      }
      window.dispatchEvent(new CustomEvent("weavien:host-ai-open", { detail: {
        request_id: requestId, source: String(payload.source || "native-titlebar"),
        duplicate, received_at: performance.now(),
      }}));
    } else if (message.type === "ai.toggle") {
      window.dispatchEvent(new CustomEvent("weavien:host-ai-toggle", { detail: {
        source: String(payload.source || "native-titlebar"),
      }}));
    } else if (message.type === "window.request-close") {
      // Reuse the existing frontend confirmation/save-drain/close sequence.
      clickSelector('#window-controls [data-window-action="close"]');
    } else if (message.type === "window.state") {
      document.documentElement.dataset.nativeWindowState = String(payload.state || "");
    }
    if (message.request_id) postHost("host.ack", { ref_request_id: message.request_id });
  });

  function attachDocumentSignals() {
    // Keep the old topbar DOM as an invisible anchor for its existing menu and
    // control handlers. It stays out of flow and cannot intercept page input.
    const header = document.getElementById("app-header");
    if (header) {
      Object.assign(header.style, {
        position: "fixed", top: "0", left: "0", right: "0",
        height: "34px", minHeight: "34px", opacity: "0",
        pointerEvents: "none", zIndex: "-1", overflow: "visible",
      });
      header.setAttribute("aria-hidden", "true");
    }
    let lastStatus = null;
    let lastTitle = null;
    const notify = () => {
      const status = document.getElementById("disk-state");
      const file = document.getElementById("file-name");
      const nextStatus = status?.textContent || "";
      const nextTitle = file && !file.hidden ? (file.textContent || "Weavien 2.0") : null;
      if (status && nextStatus !== lastStatus) {
        lastStatus = nextStatus;
        postHost("document.save_status", { status: nextStatus });
      }
      if (nextTitle && nextTitle !== lastTitle) {
        lastTitle = nextTitle;
        postHost("document.title", { title: nextTitle });
      }
    };
    const observer = new MutationObserver(notify);
    for (const selector of ["#disk-state", "#file-name"]) {
      const element = document.querySelector(selector);
      if (element) observer.observe(element, { subtree: true, childList: true, characterData: true, attributes: true });
    }
    notify();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", attachDocumentSignals, { once: true });
  else attachDocumentSignals();

  Object.defineProperty(globalThis, "__WEAVIEN_HOST_API_READY__", { value: apiReady, configurable: false });
})();
