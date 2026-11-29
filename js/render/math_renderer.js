import { renderToString } from "../../public/vendor/katex.mjs";

const CACHE_LIMIT = 256;
const mathmlCache = new Map();

export function cachedMathML(tex, display) {
  const key = `${display ? "D" : "I"}\u0000${tex}`;
  if (mathmlCache.has(key)) {
    const hit = mathmlCache.get(key);
    mathmlCache.delete(key);
    mathmlCache.set(key, hit);
    return hit;
  }

  const html = renderToString(tex, {
    displayMode: Boolean(display),
    output: "mathml",
    throwOnError: false,
    strict: "ignore",
  });

  if (mathmlCache.size >= CACHE_LIMIT) {
    mathmlCache.delete(mathmlCache.keys().next().value);
  }
  mathmlCache.set(key, html);
  return html;
}

export function registerMathRenderer(registry) {
  registry.register("math", {
    create(data) {
      const display = Boolean(data?.display);
      const tex = String(data?.tex ?? "");
      // Both inline and display math are replacement UNITs. Their renderer root
      // therefore stays inline-safe; display layout is presentation CSS only.
      const host = document.createElement("span");
      host.className = display ? "wv-math-view wv-math-block" : "wv-math-view wv-math-inline";
      host.dataset.tex = tex;

      try {
        host.innerHTML = cachedMathML(tex, display);
      } catch (error) {
        host.classList.add("is-error");
        host.textContent = tex || "math";
        host.title = String(error?.message || error || "math render error");
      }
      return host;
    },
  });
}
