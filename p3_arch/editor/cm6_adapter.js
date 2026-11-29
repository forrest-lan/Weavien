"use strict";

// The adapter wraps Weavien's existing Markdown editor client. It does not
// create a second document buffer or reimplement CM6 transactions.
import { createEditorRuntime } from "../../source/js/editor/cm/editor_client.js";

const EMPTY_RENDERER_REGISTRY = Object.freeze({
  placement: () => "inline",
  create: () => document.createElement("span"),
  decorate: () => ({ className: "", attributes: {} }),
  sourceParts: () => [],
});

export class CM6EditorAdapter {
  constructor({ parent, protocol, registry = EMPTY_RENDERER_REGISTRY, commitDelay = 120 }) {
    this.parent = parent;
    this.protocol = protocol;
    this.registry = registry;
    this.commitDelay = commitDelay;
    this.client = null;
    this._contentListeners = new Set();
    this._selectionListeners = new Set();
    this._onContent = event => {
      // Content stays inside the CM6/Document protocol. Only detached event
      // metadata is exposed through the generic adapter contract.
      for (const callback of [...this._contentListeners]) callback(Object.freeze({ ...event.detail }));
    };
    this._onSelection = event => {
      for (const callback of [...this._selectionListeners]) callback(event.detail?.selection ?? null);
    };
  }

  async mount(snapshot = null) {
    if (this.client) throw new Error("CM6 adapter is already mounted");
    if (snapshot) this.protocol.setInitialSnapshot(snapshot);
    this.client = createEditorRuntime({
      parent: this.parent,
      protocol: this.protocol,
      registry: this.registry,
      commitDelay: this.commitDelay,
    });
    this.client.addEventListener("document.change", this._onContent);
    this.client.addEventListener("selection.change", this._onSelection);
    try {
      await this.client.start();
      return this.getCapabilities();
    } catch (error) {
      this.client.removeEventListener("document.change", this._onContent);
      this.client.removeEventListener("selection.change", this._onSelection);
      if (this.client._flushTimer) clearTimeout(this.client._flushTimer);
      this.client._settleAllIntentWaiters?.({ ok: false, reason: "editor_mount_failed" });
      this.client._configApi?.detach?.(this.client.view);
      this.client.view?.destroy?.();
      this.client = null;
      throw error;
    }
  }

  getContent() {
    this._requireMounted();
    return this.client.getText();
  }

  getSelection() {
    this._requireMounted();
    return this.client.getSelection();
  }

  setSelection(selection) {
    this._requireMounted();
    this.client.setSelection(selection);
  }

  applyTransaction(transaction) {
    this._requireMounted();
    const spec = {};
    if (transaction?.changes != null) spec.changes = transaction.changes;
    if (transaction?.selection != null) spec.selection = transaction.selection;
    if (transaction?.scrollIntoView === true) spec.scrollIntoView = true;
    if (!Object.keys(spec).length) return false;
    this.client.view.dispatch(spec);
    return true;
  }

  replaceSelection(text) {
    this._requireMounted();
    const selection = this.client.getSelection();
    if (!selection) throw new Error("CM6 selection is unavailable");
    // Route through WeavienEditorClient's public change boundary so its
    // WorkingJournal sees the same transaction CM6 applies to its own state.
    this.client.applyChanges({ from: selection.from, to: selection.to, insert: String(text) },
      { origin: "editor-adapter" });
  }

  insertContent(text) { this.replaceSelection(text); }
  focus() { this._requireMounted(); return this.client.focus(); }
  undo() { this._requireMounted(); return this.client.undo(); }
  redo() { this._requireMounted(); return this.client.redo(); }
  async flush() { this._requireMounted(); return this.client.flush(); }

  getEditorState() {
    this._requireMounted();
    const history = this.client.getHistoryState();
    return {
      documentLength: this.client.getDocumentLength(),
      selection: this.client.getSelection(),
      revision: this.client.getRevision(),
      sourceStable: this.client.getDocumentState().sourceStable,
      canUndo: history.canUndo,
      canRedo: history.canRedo,
    };
  }

  getScrollPosition() {
    this._requireMounted();
    const node = this.client.view.scrollDOM;
    return { top: node.scrollTop, left: node.scrollLeft };
  }

  setScrollPosition(position = {}) {
    this._requireMounted();
    const node = this.client.view.scrollDOM;
    node.scrollTop = Math.max(0, Number(position.top) || 0);
    node.scrollLeft = Math.max(0, Number(position.left) || 0);
  }

  getCapabilities() {
    return Object.freeze({
      base: ["mount", "unmount", "focus", "getContent", "getSelection", "setSelection",
        "onContentChange", "onSelectionChange", "getCapabilities"],
      optional: {
        applyTransaction: true,
        replaceSelection: true,
        insertContent: true,
        getEditorState: true,
        undo: true,
        redo: true,
        getScrollPosition: true,
        setScrollPosition: true,
      },
      editorId: "weavien.editor.markdown.cm6",
      documentPersistence: false,
      ownsDocumentState: false,
    });
  }

  onContentChange(callback) { return this._subscribe(this._contentListeners, callback); }
  onSelectionChange(callback) { return this._subscribe(this._selectionListeners, callback); }

  _subscribe(listeners, callback) {
    if (typeof callback !== "function") throw new TypeError("listener must be a function");
    listeners.add(callback);
    let active = true;
    return () => { if (active) listeners.delete(callback); active = false; };
  }

  _requireMounted() {
    if (!this.client?.view) throw new Error("CM6 adapter is not mounted");
  }

  async unmount() {
    const client = this.client;
    if (!client) return;
    this.client = null;
    client.removeEventListener("document.change", this._onContent);
    client.removeEventListener("selection.change", this._onSelection);
    this._contentListeners.clear();
    this._selectionListeners.clear();
    if (client._flushTimer) clearTimeout(client._flushTimer);
    try {
      await client.flush();
    } finally {
      client._settleAllIntentWaiters?.({ ok: false, reason: "editor_unmounted" });
      client._configApi?.detach?.(client.view);
      client.tempViewManager?.dispose?.("editor-unmounted");
      client.view?.destroy?.();
      client.view = null;
    }
  }
}
