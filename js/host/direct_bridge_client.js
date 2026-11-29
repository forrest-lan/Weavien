export async function waitForHostApi(timeout = 15000) {
  if (globalThis.pywebview?.api) return globalThis.pywebview.api;
  return new Promise((resolve, reject) => {
    const ready = () => {
      if (!globalThis.pywebview?.api) return;
      clearTimeout(timer); window.removeEventListener('pywebviewready', ready);
      resolve(globalThis.pywebview.api);
    };
    const timer = setTimeout(() => {
      window.removeEventListener('pywebviewready', ready);
      reject(new Error('宿主桥接未就绪；验证版不会回退启动 HTTP 服务'));
    }, timeout);
    window.addEventListener('pywebviewready', ready);
    ready();
  });
}

export async function readApplicationText(runtime, path) {
  if (globalThis.__WEAVIEN_DIRECT_BRIDGE__) {
    const result = await runtime.call('read_app_text', path);
    return { ok: Boolean(result?.ok), text: async () => {
      if (!result?.ok) throw new Error(result?.error || '读取帮助失败');
      return result.text;
    } };
  }
  return fetch(new URL('../../' + path, import.meta.url));
}

export class HostRuntimeClient extends EventTarget {
  constructor({ pollInterval = 120 } = {}) {
    super();
    this.pollInterval = pollInterval;
    this.api = null;
    this.timer = null;
    this.pending = new Set();
  }

  async connect() {
    if (globalThis.__WEAVIEN_DIRECT_BRIDGE__) {
      this.api = await waitForHostApi();
    } else if (globalThis.pywebview?.api) {
      this.api = globalThis.pywebview.api;
    } else {
      await new Promise(resolve => {
        let settled = false;
        const finish = () => {
          if (settled) return;
          settled = true;
          window.removeEventListener("pywebviewready", finish);
          resolve();
        };
        window.addEventListener("pywebviewready", finish, { once: true });
        setTimeout(finish, 250);
      });
      this.api = globalThis.pywebview?.api ?? null;
    }
    if (this.api) this.startPolling();
    return this;
  }

  get available() { return Boolean(this.api); }

  async call(method, ...args) {
    if (!this.api || typeof this.api[method] !== "function") {
      return { ok: false, unavailable: true, error: `runtime method unavailable: ${method}` };
    }
    const request = Promise.resolve().then(() => this.api[method](...args));
    this.pending.add(request);
    try { return await request; }
    finally { this.pending.delete(request); }
  }

  startPolling() {
    if (this.timer || this._stopPolling || !this.api?.poll_events) return;
    let stopped = false;

    const schedule = () => {
      if (stopped) return;
      this.timer = setTimeout(() => void tick(), this.pollInterval);
    };

    const tick = async () => {
      if (stopped) return;
      this.timer = null;
      try {
        const events = await this.call("poll_events");
        for (const item of Array.isArray(events) ? events : []) {
          this.dispatchEvent(new CustomEvent(String(item?.name || "runtime.event"), { detail: item?.payload }));
        }
      } catch (error) {
        console.debug("[Weavien runtime poll]", error);
      } finally {
        if (!stopped) schedule();
      }
    };

    this._stopPolling = () => {
      stopped = true;
      if (this.timer) clearTimeout(this.timer);
      this.timer = null;
      this._stopPolling = null;
    };
    schedule();
  }

  async drain() {
    while (this.pending.size) await Promise.allSettled(this.pending);
  }

  stop() {
    if (typeof this._stopPolling === "function") this._stopPolling();
    else if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }
}

export async function createHostRuntimeClient(options) {
  const client = new HostRuntimeClient(options);
  await client.connect();
  return client;
}
