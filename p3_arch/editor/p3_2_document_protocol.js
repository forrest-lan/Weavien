"use strict";

const VERSION = "1.0";

export class P3_2DocumentProtocol {
  constructor({ timeoutMs = 10000 } = {}) {
    this.timeoutMs = timeoutMs;
    this.snapshotValue = null;
    this._pending = new Map();
    this._onMessage = event => this._handleHostMessage(event.data);
    globalThis.chrome?.webview?.addEventListener("message", this._onMessage);
  }

  setInitialSnapshot(snapshot) { this.snapshotValue = snapshot; }
  async open(path = null) {
    const response = await this._request("document.open", path ? { path } : {});
    if (!response?.ok || !response.snapshot) throw new Error(response?.message || response?.error || "document open failed");
    this.snapshotValue = response.snapshot;
    return this.snapshotValue;
  }

  async behavior() { return { ok: true, behavior: { commit: { mode: "explicit", delayMs: 120 } } }; }
  async snapshot() {
    if (!this.snapshotValue) throw new Error("Document Service has not opened the test Markdown file");
    return { ok: true, snapshot: this.snapshotValue };
  }
  async presentation(revision, documentId = null) {
    return { ok: true, presentation: { revision, documentId: documentId || this.snapshotValue?.documentId, items: [] } };
  }

  async commit(payload) {
    const response = await this._request("document.commit", payload);
    if (response?.snapshot) this.snapshotValue = response.snapshot;
    return response;
  }

  async save(path = null) {
    const snapshot = this.snapshotValue;
    if (!snapshot) throw new Error("no active document");
    const response = await this._request("document.save", {
      documentId: snapshot.documentId,
      path: path || snapshot.path,
    });
    if (response?.snapshot) this.snapshotValue = response.snapshot;
    return response;
  }

  async reload() {
    const snapshot = this.snapshotValue;
    const response = await this._request("document.reload", {
      documentId: snapshot?.documentId,
      path: snapshot?.path,
    });
    if (response?.snapshot) this.snapshotValue = response.snapshot;
    return response;
  }

  close() {
    globalThis.chrome?.webview?.removeEventListener("message", this._onMessage);
    for (const [requestId, entry] of this._pending) {
      clearTimeout(entry.timer);
      entry.reject(new Error("document protocol closed"));
      this._pending.delete(requestId);
    }
  }

  _request(type, payload) {
    const webview = globalThis.chrome?.webview;
    if (!webview?.postMessage) return Promise.reject(new Error("WebView2 message transport is unavailable"));
    const request_id = `p3.2-${crypto.randomUUID?.() || `${Date.now()}-${Math.random()}`}`;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this._pending.delete(request_id);
        reject(new Error(`${type} timed out after ${this.timeoutMs} ms`));
      }, this.timeoutMs);
      this._pending.set(request_id, { resolve, reject, timer, type });
      try {
        webview.postMessage({ version: VERSION, type, request_id, payload: payload || {} });
      } catch (error) {
        clearTimeout(timer);
        this._pending.delete(request_id);
        reject(error);
      }
    });
  }

  _handleHostMessage(message) {
    if (message?.version !== VERSION || message?.type !== "python.document.result") return;
    const ref = message.payload?.ref_request_id;
    const entry = this._pending.get(ref);
    if (!entry) return;
    this._pending.delete(ref);
    clearTimeout(entry.timer);
    const result = message.payload?.result;
    if (result?.ok) entry.resolve(result);
    else entry.reject(new Error(result?.message || result?.error || `${entry.type} rejected`));
  }
}
