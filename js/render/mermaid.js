
/**
 * Mermaid diagram rendering boundary (read-only, optional offline engine).
 *
 * EN: Structure owns the Mermaid fenced source. Presentation requests a view.
 *     This adapter owns only transient SVG rendering and never edits Source.
 * 中：Structure 持有 Mermaid 围栏源码；Presentation 选择展示方式；
 *     本适配器只负责临时 SVG 视图，不修改 Source，也不操作 CodeMirror。
 *
 * No Mermaid runtime is bundled in alpha14.8.43. Callers must supply an
 * audited, locally packaged engine exposing async render(id, code, container).
 * Without that engine, use the original Markdown source presentation.
 */
const MAX_CODE_LENGTH = 100_000;
const MAX_SVG_LENGTH = 2_000_000;
const SAFE_ID = /^[A-Za-z][A-Za-z0-9_-]{0,79}$/;

export function canRenderMermaid(engine) {
  return Boolean(engine && typeof engine.render === "function");
}

export function validateMermaidSource(code) {
  if (typeof code !== "string") return { ok: false, reason: "source-not-string" };
  if (!code.trim()) return { ok: false, reason: "source-empty" };
  if (code.length > MAX_CODE_LENGTH) return { ok: false, reason: "source-too-long" };
  return { ok: true };
}

/** Result: { ok, svg? , reason? }. Never exposes a partially rendered DOM. */
export async function renderMermaidSvg({ code, engine, id, container } = {}) {
  const validity = validateMermaidSource(code);
  if (!validity.ok) return validity;
  if (!canRenderMermaid(engine)) return { ok: false, reason: "engine-unavailable" };
  if (typeof id !== "string" || !SAFE_ID.test(id)) return { ok: false, reason: "invalid-id" };
  try {
    // The host adapter owns Mermaid initialization/security configuration.
    // Call render only through its explicit contract, never via global window.
    const result = await engine.render(id, code, container);
    const svg = typeof result === "string" ? result : result?.svg;
    if (typeof svg !== "string" || svg.length > MAX_SVG_LENGTH ||
        !/^\s*<svg(?:\s|>)/i.test(svg)) return { ok: false, reason: "invalid-svg" };
    return { ok: true, svg };
  } catch (_) {
    return { ok: false, reason: "render-failed" };
  }
}

/**
 * SVG is untrusted output. Never assign svg to innerHTML until the host
 * sanitizes it under an allowlist. Prefer a trusted isolated SVG document.
 */
export function createMermaidSourceFallback(code, reason = "") {
  const wrapper = document.createElement("div");
  wrapper.className = "wv-mermaid-source-fallback";
  wrapper.dataset.reason = String(reason);
  const pre = document.createElement("pre");
  const source = document.createElement("code");
  source.textContent = String(code ?? "");
  pre.appendChild(source);
  wrapper.appendChild(pre);
  return wrapper;
}

/**
 * Offline Mermaid adapter / Mermaid 离线适配器.
 * The third-party chunk graph is bundled under public/vendor/mermaid/assets.
 * Imported only when preview contains Mermaid; not imported by CodeMirror.
 */
let loading;
export async function loadOfflineMermaid() {
  if (!loading) loading = import("../../public/vendor/mermaid/assets/mermaid.core-nQedeAL4.js")
    .then(({default: mermaid}) => {
      if (!mermaid || typeof mermaid.render !== "function") throw Error("Mermaid runtime unavailable");
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict", maxTextSize: 100000,
        theme: "default", suppressErrorRendering: true });
      return Object.freeze({ render: (id, code, container) => mermaid.render(id, code, container) });
    }).catch(error => { loading = undefined; throw error; });
  return loading;
}


/** Presentation-only geometry. Never queries or controls CodeMirror.
 * Read the opening SVG tag only; untrusted markup stays in a sandboxed iframe.
 * No DOM insertion or dynamic message bridge is needed.
 */
export function mermaidSvgAspectRatio(svg) {
  const start = String(svg ?? '').match(/^\s*<svg\b([^>]*)>/i);
  if (!start) return null;
  const attrs = start[1];
  const vb = attrs.match(/\bviewBox\s*=\s*["']\s*([+-]?(?:\d+\.?\d*|\.\d+))[\s,]+([+-]?(?:\d+\.?\d*|\.\d+))[\s,]+([+-]?(?:\d+\.?\d*|\.\d+))[\s,]+([+-]?(?:\d+\.?\d*|\.\d+))\s*["']/i);
  if (!vb) return null;
  const width = Number(vb[3]);
  const height = Number(vb[4]);
  if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0 || width > 1e7 || height > 1e7) return null;
  return `${width} / ${height}`;
}

/** Aspect ratio gives height:auto an intrinsic geometry; CSS clamps tall diagrams. */
export function applyMermaidFrameSizing(frame, svg) {
  const ratio = mermaidSvgAspectRatio(svg);
  if (ratio) frame.style.aspectRatio = ratio;
  else frame.classList.add('is-fallback-height');
}

/**
 * Keep the untrusted SVG in the same scriptless sandbox, but make its layout
 * match the iframe's aspect-ratio box rather than Mermaid's intrinsic pixel
 * dimensions. No parent-document DOM, selection, or scroll operations.
 */
export function mermaidFrameDocument(svg) {
  return `<!doctype html><html><head><meta charset="utf-8"><style>
    html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; }
    body > svg { display: block; width: 100% !important; height: 100% !important;
      max-width: none !important; max-height: none !important; overflow: hidden; }
  </style></head><body>${String(svg ?? '')}</body></html>`;
}


/** Mermaid's editor presentation, independent from CodeMirror and Source.
 * 中：编辑区图形只作为临时投影；点击视图由统一 Intent 回到源码。
 */
import { fencedSourceParts } from "./core_renderers.js";

let sequence = 0;
export function registerMermaidRenderer(registry) {
  registry.register("mermaid", {
    // Explicit exceptional block widget for multiline SVG; semantic BLOCK is
    // not automatically a CM block decoration.
    placement: "block",
    create(data) {
      const code = String(data?.code ?? "");
      const host = document.createElement("div");
      host.className = "wv-mermaid-editor-view";
      host.title = "点击查看或修改 Mermaid 源码";
      host.replaceChildren(createMermaidSourceFallback(code, "loading"));
      const id = `wvmermaideditor${++sequence}`;
      void (async () => {
        try {
          const engine = await loadOfflineMermaid();
          if (!host.isConnected) return;
          const result = await renderMermaidSvg({ engine, code, id });
          if (!host.isConnected) return;
          if (!result.ok) {
            host.replaceChildren(createMermaidSourceFallback(code, result.reason));
            return;
          }
          const frame = document.createElement("iframe");
          frame.className = "wv-mermaid-editor-frame";
          frame.setAttribute("sandbox", "");
          frame.setAttribute("title", "Mermaid 流程图（点击返回源码）");
          frame.setAttribute("referrerpolicy", "no-referrer");
          applyMermaidFrameSizing(frame, result.svg);
          frame.srcdoc = mermaidFrameDocument(result.svg);
          host.replaceChildren(frame);
        } catch (_) {
          if (host.isConnected) host.replaceChildren(createMermaidSourceFallback(code, "engine-failed"));
        }
      })();
      return host;
    },
    // Source syntax highlighting remains available when the generic reveal intent is active.
    sourceParts(data) { return fencedSourceParts(data); },
    decorate(data) {
      return { className: "wv-code-block wv-mermaid", attributes: { "data-structure": "mermaid" } };
    },
  });
}
