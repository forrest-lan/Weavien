import { loadOfflineMermaid, renderMermaidSvg, createMermaidSourceFallback, applyMermaidFrameSizing, mermaidFrameDocument } from "../../render/mermaid.js";
import { createReadOnlyMindmap } from "../../render/mindmap_renderer.js";

function cleanBlockText(renderer, value) {
  let text = String(value || "").trim();
  if (renderer === "heading") text = text.replace(/^#{1,6}\s+/, "");
  if (renderer === "list-item") text = text.replace(/^\s*(?:[-+*]|\d+[.)])\s+/, "");
  if (renderer === "blockquote") text = text.replace(/^\s*>\s?/, "");
  return text;
}

function topLevelItems(presentation) {
  const allowed = new Set(["heading", "paragraph", "list-item", "blockquote", "callout", "thematic-break", "code-block", "table", "mindmap", "math", "mermaid"]);
  const seen = new Set();
  return (presentation?.items ?? []).filter(item => {
    if (!allowed.has(item.renderer)) return false;
    if (item.renderer === "math" && !item.data?.display) return false;
    const key = `${item.source?.from}:${item.source?.to}:${item.renderer}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).sort((a, b) => Number(a.source?.from || 0) - Number(b.source?.from || 0));
}

/** Map a document title to official-paper presentation without changing Markdown. */
export function resolveOfficialTitleBlocks(blocks, title) {
  const label = String(title || '').trim();
  if (!label) return blocks;
  const first = blocks[0];
  const firstText = String(first?.text || '').trim();
  const firstLine = firstText.split(/\r?\n/, 1)[0].replace(/[ \t]+#+[ \t]*$/, '').trim();
  if (first && (first.renderer === 'heading' || first.renderer === 'paragraph')
      && firstLine === label && !first.fragments && !first.nestedImages) {
    const nextLine = firstText.indexOf('\n');
    const rest = nextLine >= 0 ? firstText.slice(nextLine + 1).trim() : '';
    if (rest && first.renderer === 'paragraph') {
      // A plain opening line may share a Markdown paragraph with the following
      // lines. Splitting is local to this preview; Source remains untouched.
      first.text = rest;
      blocks.unshift({ renderer: 'document-title', text: label });
    } else if (!rest || first.renderer === 'heading') {
      first.renderer = 'document-title';
      first.text = label;
    } else {
      blocks.unshift({ renderer: 'document-title', text: label });
    }
  } else {
    blocks.unshift({ renderer: 'document-title', text: label });
  }
  return blocks;
}

export function createOfficialPreview({ editor, runtime, setStatus, getDocumentTitle = () => '' }) {
  const panel = document.createElement("section");
  panel.className = "official-preview-panel";
  panel.hidden = true;
  panel.innerHTML = `<header class="official-preview-head"><strong>公文分页预览</strong><span class="official-preview-count"></span><button class="official-preview-pdf-toggle" type="button" hidden>查看原始 PDF</button><button type="button" aria-label="关闭">×</button></header><div class="official-preview-scroll"><div class="official-preview-pages"></div></div>`;
  document.querySelector("#app-main")?.appendChild(panel);
  const pagesHost = panel.querySelector(".official-preview-pages");
  const countHost = panel.querySelector(".official-preview-count");
  const scrollHost = panel.querySelector(".official-preview-scroll");
  panel.querySelector("button[aria-label=\"关闭\"]")?.addEventListener("click", () => close());
  const pdfToggle = panel.querySelector(".official-preview-pdf-toggle");
  let fallbackPdfBytes = null;
  pdfToggle.addEventListener("click", () => {
    if (!fallbackPdfBytes) return;
    if (pdfToggle.dataset.mode === "pdf") {
      showHtmlPreview(previewRevision);
    } else {
      showPdf(fallbackPdfBytes);
      pdfToggle.dataset.mode = "pdf";
      pdfToggle.textContent = "返回排版预览";
      countHost.textContent = "原始 PDF（近似排版）";
    }
  });

  function blockSource(item) {
    // Bounded read per block instead of copying the whole document: the preview
    // only ever renders the presentation items it was given.
    const from = Math.max(0, Number(item?.source?.from) || 0);
    const to = Math.max(from, Number(item?.source?.to) || from);
    return String(editor.getTextRange?.(from, to) ?? "");
  }

  function contentBody(item) {
    // Fenced blocks carry their exact content range, so the preview reads only
    // the body it needs instead of the whole document.
    const from = Number(item?.data?.contentRange?.from);
    const to = Number(item?.data?.contentRange?.to);
    if (!Number.isInteger(from) || !Number.isInteger(to) || to < from) return "";
    return String(editor.getTextRange?.(from, to) ?? "");
  }

  function stripImageMarkdown(text, images) {
    let out = String(text || "");
    for (const img of images) {
      const markdown = `![${String(img.data?.alt ?? "")}](${String(img.data?.src ?? "")})`;
      if (out.includes(markdown)) out = out.replace(markdown, "");
    }
    return out.trim();
  }

  function buildBlocks() {
    const presentation = editor.getPresentation();
    const images = (presentation?.items ?? []).filter(item => item.renderer === "image")
      .sort((a, b) => Number(a.source?.from || 0) - Number(b.source?.from || 0));
    const consumed = new Set();
    const blocks = topLevelItems(presentation).map(item => {
      const from = Number(item.source?.from || 0);
      const to = Number(item.source?.to || from);
      const source = blockSource(item);
      const block = {
        renderer: item.renderer,
        data: item.data || {},
        text: cleanBlockText(item.renderer, source),
        body: item.renderer === "code-block" || item.renderer === "mermaid" ? contentBody(item) : "",
        from,
      };
      // Inline image Units are nested under their owning block in Presentation.
      // Keep their exact source spans rather than parsing Markdown again.
      const nested = images.filter(img => Number(img.source?.from) >= from && Number(img.source?.to) <= to);
      if (item.renderer === "paragraph" && nested.length) {
        let cursor = from;
        block.fragments = [];
        for (const img of nested) {
          const start = Number(img.source.from);
          const end = Number(img.source.to);
          if (start < cursor || end <= start) continue;
          if (start > cursor) block.fragments.push({ text: source.slice(cursor - from, start - from) });
          block.fragments.push({ image: img.data || {} });
          consumed.add(img);
          cursor = end;
        }
        if (cursor < to) block.fragments.push({ text: source.slice(cursor - from) });
      } else if (nested.length) {
        // A nested image must never escape as literal `![alt](src)` source, and
        // it must not be re-emitted later as a separate block either. Code and
        // diagram bodies keep it verbatim, so there it is simply consumed.
        if (item.renderer !== "code-block" && item.renderer !== "mermaid") block.nestedImages = nested;
        nested.forEach(img => consumed.add(img));
      }
      return block;
    });
    for (const img of images) {
      if (consumed.has(img)) continue;
      blocks.push({ renderer: "image", data: img.data || {}, text: "", from: Number(img.source?.from || 0) });
    }
    // Top-level images are appended after the mapped blocks; restore Source order.
    return blocks.sort((a, b) => (a.from ?? 0) - (b.from ?? 0));
  }

  function appendImage(host, data) {
    const original = String(data.src ?? "").trim();
    const uri = String(data.resolvedSrc ?? original).trim();
    const img = document.createElement("img");
    img.className = "official-image-content";
    img.alt = String(data.alt ?? "");
    if (/^(?:https?:|data:image\/|blob:)/i.test(uri) || /^(?:\/public\/|\/resource\/)/.test(uri)) {
      img.src = uri;
    }
    const fallback = document.createElement("span");
    fallback.className = "official-image-fallback";
    fallback.textContent = img.alt || original || "图片无法显示";
    fallback.hidden = Boolean(img.src);
    img.addEventListener("error", () => { img.hidden = true; fallback.hidden = false; });
    if (!img.src) img.hidden = true;
    host.append(img, fallback);
  }

  // Paginate against the actual styled A4 text area, not a character-count
  // guess. Keep blocks intact when possible; oversized blocks are reported.
  function appendMeasuredPages(blocks, revision) {
    let page = null;
    let body = null;
    let pageCount = 0;
    let oversized = 0;
    function nextPage() {
      pageCount += 1;
      page = document.createElement("article");
      page.className = "official-paper";
      body = document.createElement("section");
      body.className = "official-page-body";
      const footer = document.createElement("footer");
      footer.textContent = `— ${pageCount} —`;
      page.append(body, footer);
      pagesHost.appendChild(page);
    }
    nextPage();
    for (const block of blocks) {
      let el = renderBlock(block, revision);
      body.appendChild(el);
      if (body.scrollHeight > body.clientHeight + 1 && body.children.length > 1) {
        el.remove();
        nextPage();
        el = renderBlock(block, revision);
        body.appendChild(el);
      }
      // A single long block requires line-level splitting, which this
      // preview does not yet support. Never silently pretend it fits.
      if (body.scrollHeight > body.clientHeight + 1) {
        oversized += 1;
        page.dataset.overflow = "true";
      }
    }
    return { pageCount, oversized };
  }

  let diagramSerial = 0;
  async function populateDiagram(host, code, revision) {
    const pending = createMermaidSourceFallback(code, "loading");
    host.replaceChildren(pending);
    try {
      const engine = await loadOfflineMermaid();
      if (revision !== previewRevision || !host.isConnected) return;
      const result = await renderMermaidSvg({ code, engine, id: `wvmermaid${++diagramSerial}` });
      if (revision !== previewRevision || !host.isConnected) return;
      if (!result.ok) { host.replaceChildren(createMermaidSourceFallback(code, result.reason)); return; }
      // Untrusted SVG lives in a scriptless, origin-isolated iframe.
      // Never insert Mermaid SVG via innerHTML into the application document.
      const frame = document.createElement("iframe");
      frame.className = "official-mermaid-frame";
      frame.setAttribute("sandbox", "");
      frame.setAttribute("title", "Mermaid 图表预览");
      frame.setAttribute("loading", "lazy");
      frame.setAttribute("referrerpolicy", "no-referrer");
      applyMermaidFrameSizing(frame, result.svg);
      frame.srcdoc = mermaidFrameDocument(result.svg);
      host.replaceChildren(frame);
    } catch (_) {
      if (revision === previewRevision && host.isConnected)
        host.replaceChildren(createMermaidSourceFallback(code, "offline-engine-failed"));
    }
  }

  function renderBlock(block, revision) {
    const el = document.createElement("div");
    el.className = `official-block official-${block.renderer}`;
    if (block.isOfficialRecipient) el.classList.add("official-recipient");
    const text = String(block.text || "").trim();
    if (block.renderer !== "document-title") {
      if (/^[一二三四五六七八九十百]+[、．.]/.test(text)) el.classList.add("official-level-1");
      else if (/^[（(][一二三四五六七八九十]+[）)]/.test(text)) el.classList.add("official-level-2");
      if (/^附件\s*[:：]/.test(text)) el.classList.add("official-attachment");
      if (/^\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日\s*$/.test(text)) el.classList.add("official-date");
    }
    if (block.renderer === "thematic-break") {
      el.appendChild(document.createElement("hr"));
    } else if (block.renderer === "table") {
      const table = document.createElement("table");
      const rows = [block.data?.headers || [], ...(block.data?.rows || [])];
      rows.forEach((row, ri) => {
        const tr = document.createElement("tr");
        row.forEach(cell => { const td = document.createElement(ri === 0 ? "th" : "td"); td.textContent = String(cell ?? ""); tr.appendChild(td); });
        table.appendChild(tr);
      });
      el.appendChild(table);
    } else if (block.renderer === "mindmap") {
      el.appendChild(createReadOnlyMindmap(block.data));
    } else if (block.renderer === "image") {
      appendImage(el, block.data);
    } else if (block.renderer === "mermaid") {
      // A diagram source is shown as the block it is; the preview is a
      // pagination surface, not a diagram canvas, but it must not drop it.
      const diagramHost = document.createElement("div");
      diagramHost.className = "official-mermaid-diagram";
      el.appendChild(diagramHost);
      // Defer until page is connected; renderer stays outside CM update/measure.
      queueMicrotask(() => {
        if (revision === previewRevision && diagramHost.isConnected)
          pendingDiagrams.push(populateDiagram(diagramHost, String(block.data?.code ?? block.body ?? ""), revision));
      });
    } else if (block.renderer === "code-block") {
      const pre = document.createElement("pre");
      pre.className = "official-code";
      pre.textContent = String(block.body ?? block.text ?? "");
      el.appendChild(pre);
    } else if (block.fragments) {
      for (const fragment of block.fragments) {
        if (fragment.image) appendImage(el, fragment.image);
        else el.appendChild(document.createTextNode(fragment.text));
      }
    } else if (block.nestedImages) {
      el.appendChild(document.createTextNode(stripImageMarkdown(block.text, block.nestedImages)));
      for (const img of block.nestedImages) appendImage(el, img.data || {});
    } else {
      el.textContent = block.text;
    }
    return el;
  }

  let pendingDiagrams = [];

  let previewRevision = 0;
  let currentPdfUrl = null;
  function releasePdf() {
    if (currentPdfUrl) URL.revokeObjectURL(currentPdfUrl);
    currentPdfUrl = null;
  }
  function showPdf(bytes) {
    releasePdf();
    const url = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
    currentPdfUrl = url;
    const frame = document.createElement("iframe");
    frame.className = "official-pdf-frame";
    frame.title = "公文 PDF 分页预览（只读）";
    frame.src = url;
    frame.setAttribute("loading", "eager");
    pagesHost.replaceChildren(frame);
    pagesHost.classList.remove("official-html-mode");
    scrollHost.classList.remove("official-html-mode");
  }

  function showHtmlPreview(revision) {
    if (revision !== previewRevision || panel.hidden) return;
    releasePdf();
    pagesHost.replaceChildren();
    pagesHost.classList.add("official-html-mode");
    scrollHost.classList.add("official-html-mode");
    const blocks = buildBlocks();
    // Source first nonblank content is the title, not the filename. Never edit Source.
    const first = blocks.find(b => String(b.text || "").trim());
    if (first && (first.renderer === "heading" || first.renderer === "paragraph")) {
      const title = String(first.text).trim().split(/\r?\n/, 1)[0].replace(/[ \t]+#+[ \t]*$/, "").trim();
      resolveOfficialTitleBlocks(blocks, title);
    }
    // The first addressee paragraph immediately following the document title is
    // flush-left in official documents. Scope this to a recipient-like line;
    // never remove the indent from later body paragraphs ending in a colon.
    const titleIndex = blocks.findIndex(b => b.renderer === "document-title");
    if (titleIndex >= 0) {
      const following = blocks.slice(titleIndex + 1).find(b => String(b.text || "").trim());
      const recipient = String(following?.text || "").trim();
      if (following?.renderer === "paragraph" && !recipient.includes("\n")
          && /^[^。！？!?]{2,120}[：:]$/.test(recipient)) {
        following.isOfficialRecipient = true;
      }
    }
    const { pageCount, oversized } = appendMeasuredPages(blocks, revision);
    countHost.textContent = `HTML 公文排版预览 · ${pageCount} 页（与 Word 可能存在分页差异）${oversized ? ` · ${oversized} 处溢出` : ""}`;
    pdfToggle.hidden = !fallbackPdfBytes;
    pdfToggle.dataset.mode = "html";
    pdfToggle.textContent = "查看原始 PDF";
    setStatus?.("公文 HTML 排版预览已生成（仅预览窗口应用专用样式）");
  }

  async function refresh() {
    const revision = ++previewRevision;
    releasePdf();
    fallbackPdfBytes = null;
    pdfToggle.hidden = true;
    pagesHost.replaceChildren();
    countHost.textContent = "正在生成预览…";
    try {
      if (!runtime?.available) throw new Error("当前环境无法调用 PDF 预览服务");
      const result = await runtime.call("render_official_preview", editor.getText());
      if (revision !== previewRevision || panel.hidden) return;
      if (!result?.ok || !result.pdfBase64) throw new Error(result?.error || "没有返回可预览的 PDF");
      const bytes = Uint8Array.from(atob(result.pdfBase64), ch => ch.charCodeAt(0));
      if (result.engine === "word") {
        showPdf(bytes);
        countHost.textContent = "Word 同版 PDF 预览";
        setStatus?.("公文 Word 同版 PDF 预览已生成");
      } else {
        fallbackPdfBytes = bytes;
        showHtmlPreview(revision);
      }
    } catch (error) {
      if (revision !== previewRevision) return;
      // Browser preview is usable even when PDF backends cannot start.
      try { showHtmlPreview(revision); }
      catch (_) {
        const message = document.createElement("p");
        message.className = "official-preview-unavailable";
        message.textContent = `${error.message || error}。请检查预览组件是否可用。`;
        pagesHost.replaceChildren(message);
        countHost.textContent = "预览不可用";
        setStatus?.(message.textContent);
      }
    }
  }

  function open() {
    panel.hidden = false;
    document.body.classList.add("official-preview-open");
    void refresh();
  }

  function close() {
    ++previewRevision;
    pagesHost.replaceChildren();
    releasePdf();
    fallbackPdfBytes = null;
    scrollHost.classList.remove("official-html-mode");
    pagesHost.classList.remove("official-html-mode");
    panel.hidden = true;
    document.body.classList.remove("official-preview-open");
  }

  async function print() {
    open();
    setStatus?.("请使用 Word 导出的 DOCX 打印公文，保证与预览一致");
  }

  function toggle() { panel.hidden ? open() : close(); }
  return Object.freeze({ open, close, toggle, refresh, print, get visible() { return !panel.hidden; } });

}
