function normalizeRenderer(renderer) {
  if (typeof renderer === "function") return { create: renderer, placement: "unit" };
  if (!renderer || typeof renderer !== "object") {
    throw new TypeError("renderer must be a function or renderer object");
  }
  return { ...renderer, placement: renderer.placement === "block" ? "block" : "unit" };
}

export class RenderRegistry {
  constructor() {
    this._renderers = new Map();
    this._contributions = new Map();
  }

  /**
   * Register one renderer name. Ownership is explicit: a second registration of
   * the same name is a conflict, not a silent override. Core bootstrap
   * registers every name once; extensions must choose a new name.
   */
  register(name, renderer) {
    if (!name) throw new TypeError("renderer name is required");
    const key = String(name);
    if (this._renderers.has(key)) {
      throw new Error(`renderer already registered: ${key}`);
    }
    const entry = normalizeRenderer(renderer);
    this._renderers.set(key, entry);
    return () => {
      if (this._renderers.get(key) === entry) this._renderers.delete(key);
    };
  }

  syncContributions(entries, installers) {
    const desired = new Map(entries.map(item => [item.id, item.owner]));
    const added = new Map();
    const previousRenderers = new Map(this._renderers);
    const previousContributions = new Map(this._contributions);
    try {
      for (const [id, entry] of this._contributions) {
        if (desired.has(id) && desired.get(id) !== entry.owner) {
          for (const cleanup of entry.cleanups) cleanup();
          this._contributions.delete(id);
        }
      }
      for (const [id, owner] of desired) {
        const current = this._contributions.get(id);
        if (current) continue;
        const install = installers.get(id);
        if (!install) throw new Error(`unsupported renderer contribution: ${id}`);
        const cleanups = [];
        added.set(id, { owner, cleanups });
        install({ register: (name, renderer) => {
          const cleanup = this.register(name, renderer);
          cleanups.push(cleanup);
          return cleanup;
        } });
      }
    } catch (error) {
      for (const entry of [...added.values()].reverse()) {
        for (const cleanup of entry.cleanups.reverse()) cleanup();
      }
      this._renderers = previousRenderers;
      this._contributions = previousContributions;
      throw error;
    }
    let changed = added.size > 0;
    for (const [id, entry] of this._contributions) {
      if (desired.has(id)) continue;
      for (const cleanup of entry.cleanups.reverse()) cleanup();
      this._contributions.delete(id);
      changed = true;
    }
    for (const [id, entry] of added) this._contributions.set(id, entry);
    return changed;
  }

  get(name) {
    return this._renderers.get(String(name)) ?? null;
  }


  placement(name) {
    return this.get(name)?.placement === "block" ? "block" : "unit";
  }

  decorate(name, data, context) {
    const renderer = this.get(name);
    if (!renderer?.decorate) {
      return { className: "weavien-render-missing", attributes: { "data-renderer": String(name) } };
    }
    const spec = renderer.decorate(data ?? {}, context ?? {}) ?? {};
    return {
      className: String(spec.className ?? "").trim(),
      attributes: { ...(spec.attributes ?? {}) },
    };
  }

  sourceParts(name, data, context) {
    const renderer = this.get(name);
    if (!renderer?.sourceParts) return [];
    const parts = renderer.sourceParts(data ?? {}, context ?? {}) ?? [];
    if (!Array.isArray(parts)) throw new TypeError(`renderer ${name} sourceParts must return an array`);
    return parts.map((part, index) => {
      const from = Number(part?.range?.from);
      const to = Number(part?.range?.to);
      if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from) {
        throw new RangeError(`renderer ${name} sourceParts[${index}] has invalid range`);
      }
      const visibility = String(part?.visibility || "always");
      if (!new Set(["always", "on-interaction"]).has(visibility)) {
        throw new TypeError(`renderer ${name} sourceParts[${index}] has invalid visibility`);
      }
      // Optional derived inline label. The CM backend handles it generically.
      const replacementText = part?.replacementText;
      if (replacementText !== undefined
          && (visibility !== "on-interaction" || typeof replacementText !== "string"
            || replacementText.length > 64)) {
        throw new TypeError(`renderer ${name} sourceParts[${index}] has invalid replacementText`);
      }
      return {
        role: String(part?.role || "source"),
        range: { from, to },
        visibility,
        ...(replacementText === undefined ? {} : { replacementText }),
      };
    });
  }

  createTemp(name, data, context) {
    const renderer = this.get(name);
    if (!renderer?.createTemp) return null;
    const temp = renderer.createTemp(data ?? {}, context ?? {});
    if (!temp || !(temp.dom instanceof Node) || typeof temp.collect !== "function") {
      throw new TypeError(`renderer ${name} temp view must return {dom, collect}`);
    }
    return temp;
  }

  create(name, data, context) {
    const renderer = this.get(name);
    if (!renderer?.create) {
      const fallback = document.createElement("span");
      fallback.textContent = `[renderer:${name}]`;
      fallback.className = "weavien-render-missing";
      return fallback;
    }
    const dom = renderer.create(data ?? {}, context ?? {});
    if (!(dom instanceof Node)) throw new TypeError(`renderer ${name} must return a DOM Node`);
    return dom;
  }
}

/** Stable, minimal global surface for extension renderer registration. */
export function exposeRendererExtensionAPI(registry, target = globalThis) {
  if (!registry || typeof registry.register !== "function" || typeof registry.get !== "function") {
    throw new TypeError("render registry is required");
  }
  const publicApi = Object.freeze({
    registerRenderer: (name, renderer) => registry.register(name, renderer),
    hasRenderer: name => Boolean(registry.get(name)),
  });
  Object.defineProperty(target, "WeavienExtensions", {
    configurable: false,
    enumerable: true,
    writable: false,
    value: publicApi,
  });
  return publicApi;
}
