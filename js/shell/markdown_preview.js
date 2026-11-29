import { cachedMathML } from "../render/math_renderer.js";
import { loadOfflineMermaid, renderMermaidSvg } from "../render/mermaid.js";

let diagramId = 0;

export async function renderMarkdownPreviewHtml(html) {
  const page = new DOMParser().parseFromString(html, "text/html");
  const policy = page.createElement("meta");
  policy.httpEquiv = "Content-Security-Policy";
  policy.content = "default-src 'none'; img-src data:; style-src 'unsafe-inline'";
  page.head.prepend(policy);
  for (const node of page.querySelectorAll(".math, .math-inline")) {
    const tex = node.textContent;
    try {
      node.innerHTML = cachedMathML(tex, node.classList.contains("math"));
      node.style.cssText = "overflow:auto;background:none;border:0";
    } catch {
      node.title = "公式无法渲染";
    }
  }
  const diagrams = [...page.querySelectorAll('pre[data-language="mermaid"]')];
  if (diagrams.length) {
    const engine = await loadOfflineMermaid().catch(() => null);
    // Mermaid's render calls share DOM state. Render sequentially.
    for (const node of diagrams) {
      const result = await renderMermaidSvg({ code: node.textContent, engine, id: `wvReadPreview${++diagramId}` });
      if (!result.ok) {
        const note = page.createElement("p");
        note.textContent = "Mermaid 图表无法渲染，以下保留原始代码。";
        node.before(note);
        continue;
      }
      const diagram = page.createElement("img");
      diagram.alt = "Mermaid 图表";
      const svg = encodeURIComponent(result.svg);
      diagram.src = `data:image/svg+xml;charset=utf-8,${svg}`;
      node.replaceWith(diagram);
    }
  }
  return "<!doctype html>" + page.documentElement.outerHTML;
}

export async function openMarkdownPreview({ runtime, editor, title, path, setStatus }) {
  const dialog = document.createElement("dialog");
  dialog.className = "wv-markdown-preview";
  dialog.setAttribute("aria-label", "Markdown 预览");
  const header = document.createElement("header");
  const label = document.createElement("strong");
  label.textContent = title;
  const close = document.createElement("button");
  close.textContent = "关闭";
  close.addEventListener("click", () => dialog.close());
  header.append(label, close);
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.textContent = "正在渲染…";
  dialog.append(header, status);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  document.body.append(dialog);
  dialog.showModal();
  try {
    const result = await runtime.call("render_print_html", editor.getText(), title, "light", path);
    if (!result?.ok) throw new Error(result?.error || "预览不可用");
    if (!dialog.open) return;
    const html = await renderMarkdownPreviewHtml(result.html);
    if (!dialog.open) return;
    const frame = document.createElement("iframe");
    frame.title = "Markdown 文档";
    frame.setAttribute("sandbox", "");
    frame.srcdoc = html;
    status.replaceWith(frame);
  } catch (error) {
    if (!dialog.open) return;
    status.textContent = `预览失败：${error.message}`;
    setStatus(status.textContent);
  }
}
