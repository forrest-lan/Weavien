import { Decoration, EditorView, ViewPlugin } from "../../../public/codemirror/codemirror.bundle.js";

// Navigation is an explicit modifier-click; an ordinary click still belongs to CM6.
export function safeLinkDestination(raw, base = globalThis.document?.baseURI || "https://localhost/") {
  try {
    if (!/^(?:https?:|mailto:)/i.test(String(raw || "").trim())) return null;
    const url = new URL(String(raw || ""), base);
    return ["http:", "https:", "mailto:"].includes(url.protocol) ? url.href : null;
  } catch { return null; }
}

export function internalLinkTarget(raw) {
  const href = String(raw || "").trim();
  if (!href || /^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(href)) return null;
  const [filePart, ...fragmentParts] = href.split("#");
  if (!filePart && !fragmentParts.length) return null;
  let file, anchor;
  try {
    file = decodeURIComponent(filePart).replace(/\\/g, "/");
    anchor = fragmentParts.length ? decodeURIComponent(fragmentParts.join("#")) : "";
  } catch { return null; }
  if (file.startsWith("/") || /^[a-z]:/i.test(file) || file.includes("\0")) return null;
  if (file && !/\.(?:md|markdown|org)$/i.test(file)) return null;
  return { file, anchor };
}

export function createLinkClickExtension(
  open = url => window.open(url, "_blank", "noopener,noreferrer"),
  navigateInternal = () => false,
) {
  return EditorView.domEventHandlers({
    click(event, view) {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.button !== 0) return false;
      if (!view.state.selection.main.empty) return false;
      const link = event.target instanceof Element
        ? event.target.closest(".wv-link[data-href], .wv-autolink[data-href]") : null;
      if (!link || !view.contentDOM.contains(link)) return false;
      const href = link.getAttribute("data-href");
      const target = internalLinkTarget(href);
      if (target) {
        event.preventDefault();
        navigateInternal(target);
        return true;
      }
      const url = safeLinkDestination(href);
      if (!url) return false;
      event.preventDefault();
      open(url);
      return true;
    },
  });
}

// Source decorations for code/quotes have opaque backgrounds. A CM6 mark for
// the selected text is painted *inside* those marks and remains visible while
// CM6 retains full control over selection, caret and transactions.
export function createReadableSelectionExtension(getPresentation) {
  const targetRenderers = new Set(["blockquote", "code-block", "code-inline"]);
  const highlight = Decoration.mark({ class: "wv-readable-selection" });
  const rangesFor = state => {
    const items = (getPresentation()?.items || []).filter(item => targetRenderers.has(item?.renderer));
    const result = [];
    for (const selected of state.selection.ranges) {
      if (selected.empty) continue;
      for (const item of items) {
        const from = Math.max(selected.from, Number(item.source?.from));
        const to = Math.min(selected.to, Number(item.source?.to));
        if (Number.isInteger(from) && Number.isInteger(to) && from >= 0 && to <= state.doc.length && from < to) {
          result.push(highlight.range(from, to));
        }
      }
    }
    result.sort((a, b) => a.from - b.from || a.to - b.to);
    const merged = [];
    for (const range of result) {
      const prev = merged[merged.length - 1];
      if (prev && range.from <= prev.to) {
        merged[merged.length - 1] = highlight.range(prev.from, Math.max(prev.to, range.to));
      } else merged.push(range);
    }
    return Decoration.set(merged);
  };
  return ViewPlugin.fromClass(class {
    constructor(view) { this.decorations = rangesFor(view.state); }
    update(update) {
      if (update.selectionSet || update.docChanged || update.viewportChanged || update.transactions.length) {
        this.decorations = rangesFor(update.state);
      }
    }
  }, { decorations: value => value.decorations });
}
