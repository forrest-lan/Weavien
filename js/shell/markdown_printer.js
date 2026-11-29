import { basename } from "./workspace_files_panel.js";
import { cachedMathML } from "../render/math_renderer.js";

/** Ordinary Markdown printing is separate from official-document pagination. */
export function createMarkdownPrinter({ runtime, editor, setStatus, getTitle = () => "Document" }) {
  let printing = false;
  async function print() {
    if (printing) return false;
    printing = true;
    let frame = null;
    try {
      if (!runtime.available) throw new Error("普通打印需要桌面运行环境");
      setStatus?.("正在生成 Markdown 打印文档…");
      const result = await runtime.call("render_print_html", editor.getText(), getTitle(), "light");
      if (!result?.ok || !result.html) throw new Error(result?.error || "生成打印文档失败");
      frame = document.createElement("iframe");
      frame.title = "Markdown 打印文档";
      frame.setAttribute("sandbox", "allow-same-origin allow-modals");
      frame.style.cssText = "position:fixed;left:0;top:0;width:1px;height:1px;opacity:0;pointer-events:none;border:0";
      const currentFrame = frame;
      document.body.appendChild(frame);
      await new Promise((resolve, reject) => {
        currentFrame.onload = resolve;
        currentFrame.onerror = () => reject(new Error("打印文档加载失败"));
        currentFrame.srcdoc = result.html;
      });
      // Reuse the editor's KaTeX MathML renderer: print must not expose raw $...$.
      const printedDocument = currentFrame.contentDocument;
      for (const node of printedDocument?.querySelectorAll(".math, .math-inline") || []) {
        const display = node.classList.contains("math");
        try {
          node.innerHTML = cachedMathML(node.textContent || "", display);
          node.style.whiteSpace = "normal";
        } catch (_) { /* Keep the original text if the formula is malformed. */ }
      }
      await printedDocument?.fonts?.ready;
      await Promise.all(Array.from(currentFrame.contentDocument?.images || []).map(img => img.complete ? Promise.resolve() : new Promise(resolve => { img.onload = resolve; img.onerror = resolve; })));
      currentFrame.contentWindow?.focus();
      currentFrame.contentWindow?.print();
      setStatus?.("已打开 Markdown 打印窗口");
      // Defer removal until the native print dialog returns or completes.
      return true;
    } catch (error) {
      setStatus?.(`打印失败：${error.message || error}`);
      return false;
    } finally {
      if (frame) {
        const target = frame;
        // Browsers vary on whether print() blocks; keep the print document
        // alive briefly to avoid tearing down the page before native printing.
        setTimeout(() => target.remove(), 60_000);
      }
      printing = false;
    }
  }
  return Object.freeze({ print });
}

function stem(path) {
  return basename(path, "Untitled.md").replace(/\.[^.]+$/, "") || "Untitled";
}

function exportStem(snapshot, markdown = "") {
  // A saved Markdown file always wins. Unsaved help examples have no disk path,
  // so derive a meaningful export name from their first H1 instead of Untitled.
  const path = String(snapshot?.path || "").trim();
  if (path) return stem(path);
  const candidates = [snapshot?.filenameCandidate, snapshot?.titleCandidate, snapshot?.title, snapshot?.filename];
  const usable = value => {
    const name = String(value || "").trim().replace(/\.md$/i, "");
    return name && !/^(?:untitled|未命名(?:文档)?)(?:[\s\d_-]*)$/i.test(name) ? name : "";
  };
  for (const candidate of candidates) {
    const result = usable(candidate);
    if (result) return result;
  }
  const match = String(markdown || "").replace(/^\uFEFF/, "").match(/(?:^|\n)#{1}\s+([^\r\n]+?)(?:\s+#+)?\s*(?=\r?\n|$)/);
  const heading = usable(match?.[1]?.replace(/[\\/:*?"<>|]/g, "").trim());
  return heading || "未命名";
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

export function createExportService({ runtime, editor, getSnapshot, setStatus }) {
  async function saveText(name, text, fileTypes) {
    const result = await runtime.call("save_content_as", name, String(text ?? ""), fileTypes);
    if (result?.cancelled) return false;
    if (!result?.ok) throw new Error(result?.error || "导出失败");
    setStatus?.(`已导出 · ${basename(result.path, "Untitled.md")}`);
    return true;
  }

  // Last-resort browser-only page. The Python runtime owns the real,
  // preview-format HTML renderer; this fallback only exists so a runtime-less
  // browser session can still hand the author a printable page.
  function fallbackHtml(title) {
    const body = escapeHtml(editor.getText());
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${escapeHtml(title)}</title><style>@page{size:A4;margin:18mm 16mm}body{margin:0;background:#f3f4f6;color:#33353a;font-family:Inter,"Segoe UI","Microsoft YaHei",system-ui,sans-serif}.paper{box-sizing:border-box;max-width:900px;min-height:100vh;margin:24px auto;padding:48px 56px;background:#fff;box-shadow:0 4px 20px #0001}.source{white-space:pre-wrap;word-break:break-word;font:16px/1.85 ui-monospace,SFMono-Regular,Consolas,monospace}@media(max-width:900px){.paper{margin:0;padding:24px}}</style></head><body><main class="paper"><pre class="source">${body}</pre></main></body></html>`;
  }

  async function markdown() {
    const snapshot = getSnapshot?.();
    return saveText(`${exportStem(snapshot, editor.getText())}.md`, editor.getText(), ["Markdown (*.md)", "All files (*.*)"]);
  }

  async function html(theme = "light") {
    const snapshot = getSnapshot?.();
    const title = exportStem(snapshot, editor.getText());
    let result;
    try {
      result = await runtime.call("export_html", editor.getText(), `${title}.html`, theme, snapshot?.path || "");
    } catch (error) {
      result = { unavailable: true, error: String(error?.message || error) };
    }
    if (result?.unavailable) {
      return saveText(`${title}.html`, fallbackHtml(title), ["HTML (*.html)", "All files (*.*)"]);
    }
    if (result?.cancelled) return false;
    if (!result?.ok) throw new Error(result?.error || "HTML 导出失败");
    setStatus?.(`已导出 · ${basename(result.path, "Untitled.md")}`);
    return true;
  }

  async function docx(openWith = "", theme = "light", style = "official") {
    const snapshot = getSnapshot?.();
    // 公文 layout style and the author's colour theme are independent; the
    // runtime used to receive the theme as the style and never applied the
    // 公文 branch at all.
    const result = await runtime.call("export_docx", editor.getText(), `${exportStem(snapshot, editor.getText())}.docx`, String(style || "official"), openWith, String(theme || "light"), snapshot?.path || "");
    if (result?.cancelled) return false;
    if (!result?.ok) throw new Error(result?.error || "DOCX 导出失败");
    if (openWith && result.opened === false) {
      const target = openWith === "wps" ? "WPS" : "Word";
      setStatus?.(`已导出 · ${basename(result.path, "Untitled.md")}（未找到 ${target}，已跳过打开）`);
      return true;
    }
    setStatus?.(`已导出 · ${basename(result.path, "Untitled.md")}`);
    return true;
  }

  async function pdf(theme = "light") {
    const snapshot = getSnapshot?.();
    const result = await runtime.call("export_pdf", editor.getText(), `${exportStem(snapshot, editor.getText())}.pdf`, theme, snapshot?.path || "");
    if (result?.cancelled) return false;
    if (!result?.ok) throw new Error(result?.error || "PDF 导出失败");
    const label = basename(result.path, "Untitled.md");
    setStatus?.(result.note ? `${result.note} · ${label}` : `已导出 · ${label}`);
    return true;
  }

  return Object.freeze({ markdown, html, docx, pdf });
}
