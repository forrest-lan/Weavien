import { waitForHostApi } from "../host/direct_bridge_client.js";
export class DocumentProtocolClient {
  constructor(config) {
    this.bridge = config.bridge || null;
    this.api = config.api;
    this.token = config.token;
  }

  static async connect() {
    if (globalThis.__WEAVIEN_DIRECT_BRIDGE__) {
      const bridge = await waitForHostApi();
      if (typeof bridge.protocol_invoke !== "function") throw new Error("document bridge unavailable");
      return new DocumentProtocolClient({ bridge });
    }
    const response = await fetch("/runtime-config", { cache: "no-store" });
    const config = await response.json();
    if (!config?.ok) throw new Error("runtime config unavailable");
    return new DocumentProtocolClient(config);
  }

  async call(method, ...args) {
    if (this.bridge) return this.bridge.protocol_invoke(method, args);
    const response = await fetch(this.api, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${this.token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ method, args }),
      cache: "no-store",
    });
    const value = await response.json();
    if (!response.ok) throw new Error(value?.error || `HTTP ${response.status}`);
    return value;
  }

  snapshot() { return this.call("document_snapshot"); }
  setTitle(documentId, title) { return this.call("document_set_title", documentId, title); }
  getMetadata(documentId) { return this.call("document_get_metadata", documentId); }
  updateMetadata(documentId, values, expectedRevision = null) { return this.call("document_update_metadata", documentId, values, expectedRevision); }
  openText(text, path = null) { return this.call("document_open_text", text, path); }
  reloadExternal(documentId, text, path, expectedRevision) { return this.call("document_reload_external", documentId, text, path, expectedRevision); }
  listDocuments() { return this.call("document_list"); }
  newDocument() { return this.call("document_new"); }
  openTextNew(text, path = null) { return this.call("document_open_new", text, path); }
  activateDocument(documentId) { return this.call("document_activate", documentId); }
  closeDocument(documentId) { return this.call("document_close", documentId); }
  relocatePaths(oldPath, newPath) { return this.call("document_relocate_paths", oldPath, newPath); }
  markSaved(documentId, path = null, savedRevision = null) {
    return savedRevision == null
      ? this.call("document_mark_saved", documentId, path)
      : this.call("document_mark_saved", documentId, path, savedRevision);
  }
  commit(payload) { return this.call("document_commit", payload); }
  behavior() { return this.call("behavior_get"); }
  async presentation(revision, documentId = null) {
    const response = await this.call("presentation_get", revision, documentId);
    if (response?.ok && response.presentation && this.rendererAvailable) {
      response.presentation.items = response.presentation.items.filter(item => this.rendererAvailable(item.renderer));
    }
    return response;
  }
  resolveInteraction(payload) { return this.call("interaction_resolve", payload); }
  pluginStatus(extensionId = null) { return this.call("product_plugin_status", extensionId); }
  setPluginEnabled(extensionId, enabled) { return this.call("product_plugin_set_enabled", extensionId, enabled); }
  listProductCommands() { return this.call("product_command_list"); }
  listProductContributions(kind) { return this.call("product_contribution_list", kind); }
  shellSnapshot(generation = null) { return this.call("product_shell_snapshot", generation); }

  // Periodic fallback only. Menus and window activation request a fresh snapshot
  // immediately; frequent HTTP polling is unnecessary for local plugin changes.
  watchContributions(apply, { interval = 15000, onError = console.error } = {}) {
    let stopped = false, timer = null, generation = null, pending = null;
    const tick = async () => {
      try {
        const snapshot = await this.shellSnapshot(generation);
        if (stopped) return;
        if (!snapshot?.ok) throw new Error(snapshot?.error || "plugin snapshot unavailable");
        if (snapshot.contributions) {
          await apply(snapshot.contributions);
          generation = snapshot.generation;
        }
        return true;
      } catch (error) { if (!stopped) onError(error); return false; }
      finally { if (!stopped) timer = setTimeout(refresh, interval); }
    };
    const refresh = () => {
      if (stopped) return Promise.resolve();
      if (pending) return pending;
      clearTimeout(timer);
      pending = tick().finally(() => { pending = null; });
      return pending;
    };
    const stop = () => { stopped = true; clearTimeout(timer); };
    stop.refresh = refresh;
    void refresh();
    return stop;
  }
  runProductCommand(commandId, ...args) { return this.call("product_command_run", commandId, ...args); }
  listAgentTools() { return this.call("product_tool_list"); }
  runAgentTool(toolId, args, grants, documentId = null, revision = null, confirmed = false, timeout = 30) {
    return this.call("product_tool_run", toolId, args, grants, documentId, revision, confirmed, timeout);
  }
  info() { return this.call("protocol_info"); }
}
