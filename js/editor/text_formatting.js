/** Explicit text conversion utilities. Ordinary paste preserves Source. */
const INVISIBLE_TAGS = new Set([
  "script", "style", "head", "meta", "link", "title", "noscript", "template",
  "iframe", "object", "embed", "svg", "canvas", "audio", "video", "button",
  "input", "select", "textarea", "form",
]);

const BLOCK_TAGS = new Set([
  "address", "article", "aside", "blockquote", "body", "center", "dd", "details",
  "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form",
  "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "html", "li", "main",
  "nav", "ol", "p", "pre", "section", "table", "tbody", "td", "tfoot", "th",
  "thead", "tr", "ul",
]);

// Decorative bullet glyphs only. A literal "-", "*" or "+" is already a valid
// Markdown marker and may equally be an em dash, so it is never rewritten.
const BULLET_GLYPHS = /^[\u2022\u25cf\u25e6\u25aa\u25ab\u25a0\u2023\u2043\u2219\u25cb\u25ce\u2756\u2765\u273b\u274d\u30fb\u00b7\u2219]\s*/;
const ZERO_WIDTH = /[\u200b-\u200f\u202a-\u202e\u2060\ufeff]/g;
const ODD_SPACES = /[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]/g;

/** Horizontal whitespace is canonicalized; newlines are handled per block. */
function cleanInline(text) {
  return String(text ?? "")
    .replace(/\r\n?/g, "\n")
    .replace(ZERO_WIDTH, "")
    .replace(ODD_SPACES, " ")
    .replace(/[ \t\f\v]+/g, " ");
}

function tidyLine(text) {
  return cleanInline(text).replace(/[ \t]+$/g, "").replace(/^[ \t]+/g, "");
}

function isElement(node) {
  return node && node.nodeType === 1;
}

function tagOf(node) {
  return isElement(node) ? String(node.tagName || "").toLowerCase() : "";
}

function styleOf(node) {
  return isElement(node) ? String(node.getAttribute?.("style") || "").toLowerCase() : "";
}

function isBoldByStyle(node) {
  const style = styleOf(node);
  if (!style) return false;
  if (/font-weight\s*:\s*(bold|bolder|[6-9]00)/.test(style)) return true;
  return /font-weight\s*:\s*(normal|400|[1-5]00)/.test(style) ? false : false;
}

function isItalicByStyle(node) {
  return /font-style\s*:\s*(italic|oblique)/.test(styleOf(node));
}

function isHiddenByStyle(node) {
  const style = styleOf(node);
  return /display\s*:\s*none/.test(style);
}

function wrap(marker, inner) {
  const text = String(inner || "").trim();
  if (!text) return "";
  // Never let a marker swallow block structure or stray newlines.
  if (text.includes("\n")) return text;
  return `${marker}${text}${marker}`;
}

function renderInlineChildren(node, ctx) {
  let out = "";
  for (const child of node.childNodes) out += renderInline(child, ctx);
  return out;
}

function renderInline(node, ctx) {
  if (node.nodeType === 3) return cleanInline(node.nodeValue);
  if (node.nodeType !== 1) return "";
  const tag = tagOf(node);
  if (INVISIBLE_TAGS.has(tag) || isHiddenByStyle(node)) return "";
  const inner = renderInlineChildren(node, ctx);
  switch (tag) {
    case "br":
      return "\n";
    case "strong":
    case "b":
      return wrap("**", inner);
    case "em":
    case "i":
    case "cite":
    case "var":
      return wrap("*", inner);
    case "del":
    case "s":
    case "strike":
      return wrap("~~", inner);
    case "code":
    case "kbd":
    case "samp":
    case "tt": {
      const text = String(inner || "").replace(/`/g, "\\`").trim();
      return text ? `\`${text}\`` : "";
    }
    case "a": {
      const href = String(node.getAttribute("href") || "").trim();
      const label = String(inner || "").trim() || href;
      if (!href || /^javascript:/i.test(href)) return label;
      return `[${label}](${href.replace(/[)\s]/g, encodeURIComponent)})`;
    }
    case "img": {
      const src = String(node.getAttribute("src") || "").trim();
      if (!src || /^data:/i.test(src) && src.length > 2048) return "";
      const alt = String(node.getAttribute("alt") || "").trim();
      return src ? `![${alt}](${src})` : "";
    }
    case "sup":
    case "sub":
      return inner;
    case "span":
    case "font":
    case "u":
    case "small":
    case "mark":
    case "label": {
      let text = inner;
      if (isBoldByStyle(node)) text = wrap("**", text);
      if (isItalicByStyle(node)) text = wrap("*", text);
      return text;
    }
    default:
      // Inline by default; a wrapper that unexpectedly holds blocks keeps them
      // as separate lines instead of running the text together.
      if ([...(node.children || [])].some(child => BLOCK_TAGS.has(tagOf(child)))) {
        const parts = [];
        renderChildren(node, parts, ctx);
        return `\n${parts.join("\n")}\n`;
      }
      return inner;
  }
}

function renderParagraph(node, ctx) {
  const lines = renderInlineChildren(node, ctx).split("\n").map(line => tidyLine(line));
  while (lines.length && !lines[0]) lines.shift();
  while (lines.length && !lines[lines.length - 1]) lines.pop();
  // A <br> inside a paragraph is an intentional line break, so it is preserved
  // as Markdown's two-space hard break instead of collapsing into a soft wrap.
  return lines.map((line, index) => (index < lines.length - 1 && line ? `${line}  ` : line)).join("\n");
}

function renderList(list, out, ctx) {
  const ordered = tagOf(list) === "ol";
  const start = Number(list.getAttribute?.("start")) || 1;
  const items = [...list.children].filter(child => tagOf(child) === "li");
  items.forEach((item, index) => {
    const marker = ordered ? `${start + index}. ` : "- ";
    const nested = [];
    let inline = "";
    for (const child of item.childNodes) {
      if (child.nodeType === 3) { inline += cleanInline(child.nodeValue); continue; }
      if (child.nodeType !== 1) continue;
      const tag = tagOf(child);
      if (tag === "ul" || tag === "ol") { nested.push(child); continue; }
      if (tag === "p" || tag === "div" || tag === "section") {
        inline += (inline.trim() ? "\n" : "") + renderParagraph(child, ctx);
        continue;
      }
      inline += renderInline(child, ctx);
    }
    const lines = inline.split("\n").map(line => tidyLine(line)).filter(Boolean);
    const first = lines.shift() || "";
    const indent = "  ".repeat(ctx.depth);
    out.push(indent + marker + first);
    for (const line of lines) out.push(indent + "  " + line);
    for (const child of nested) {
      renderList(child, out, { ...ctx, depth: ctx.depth + 1 });
    }
  });
  if (items.length) out.push("");
}

function renderTable(table, out, ctx) {
  const rows = [...table.querySelectorAll("tr")];
  const matrix = [];
  for (const row of rows) {
    const cells = [...row.children].filter(cell => ["td", "th"].includes(tagOf(cell)));
    if (!cells.length) continue;
    matrix.push(cells.map(cell => tidyLine(renderInlineChildren(cell, ctx)).replace(/\n+/g, " ").replace(/\|/g, "\\|")));
  }
  if (!matrix.length) return;
  const columns = Math.max(...matrix.map(row => row.length));
  const pad = row => [...row, ...Array(Math.max(0, columns - row.length)).fill("")];
  const [header, ...rest] = matrix.map(pad);
  out.push(`| ${header.join(" | ")} |`);
  out.push(`| ${Array(columns).fill("---").join(" | ")} |`);
  for (const row of rest) out.push(`| ${row.join(" | ")} |`);
  out.push("");
}

function renderBlock(node, out, ctx) {
  const tag = tagOf(node);
  if (INVISIBLE_TAGS.has(tag) || isHiddenByStyle(node)) return;
  if (/^h[1-6]$/.test(tag)) {
    const level = Number(tag.slice(1));
    const text = tidyLine(renderInlineChildren(node, ctx));
    if (text) {
      out.push(`${"#".repeat(level)} ${text}`);
      out.push("");
    }
    return;
  }
  switch (tag) {
    case "hr":
      out.push("---", "");
      return;
    case "pre": {
      const raw = String(node.textContent ?? "").replace(/\r\n?/g, "\n").replace(/\n+$/g, "");
      out.push("```", raw, "```", "");
      return;
    }
    case "blockquote": {
      const inner = [];
      renderChildren(node, inner, ctx);
      const quoted = inner.map(line => (String(line).trim() ? `> ${line}` : ">"));
      while (quoted.length && quoted[0] === ">") quoted.shift();
      while (quoted.length && quoted[quoted.length - 1] === ">") quoted.pop();
      out.push(...quoted, "");
      return;
    }
    case "ul":
    case "ol":
      renderList(node, out, ctx);
      return;
    case "table":
      renderTable(node, out, ctx);
      return;
    default: {
      // Word wraps everything in divs: a container that holds real blocks is
      // descended into, an inline-only paragraph is emitted as one block.
      const hasBlockChild = [...(node.children || [])].some(child => BLOCK_TAGS.has(tagOf(child)));
      if (hasBlockChild) {
        renderChildren(node, out, ctx);
        return;
      }
      const text = renderParagraph(node, ctx);
      if (text) {
        out.push(text);
        // Paragraph boundaries must survive: without the separator two pasted
        // paragraphs would silently become one.
        out.push("");
      }
      return;
    }
  }
}

function renderChildren(parent, out, ctx) {
  let inline = "";
  const flush = () => {
    const text = tidyLine(inline);
    if (text) {
      out.push(text);
      out.push("");
    }
    inline = "";
  };
  for (const child of parent.childNodes) {
    if (child.nodeType === 3) { inline += (inline.trim() ? " " : "") + cleanInline(child.nodeValue); continue; }
    if (child.nodeType !== 1) continue;
    const tag = tagOf(child);
    if (INVISIBLE_TAGS.has(tag) || isHiddenByStyle(child)) continue;
    if (BLOCK_TAGS.has(tag)) {
      flush();
      renderBlock(child, out, ctx);
    } else {
      inline += renderInline(child, ctx);
    }
  }
  flush();
}

const LIST_LINE = /^\s*(?:[-*+]|\d+\.)\s/;

/** Decorative bullets become the canonical Markdown list marker. */
function normalizeBulletLine(line) {
  return BULLET_GLYPHS.test(line) ? line.replace(BULLET_GLYPHS, "- ") : line;
}

/** Preserve Markdown's two-space hard break while removing invisible trailing space. */
function stripTrailing(line) {
  const match = String(line).match(/[ \t]+$/);
  if (!match) return String(line);
  const keep = match[0].replace(/\t/g, "  ").length >= 2 ? "  " : "";
  return String(line).slice(0, -match[0].length) + keep;
}

/** Join emitted blocks with canonical Markdown spacing. */
function assemble(lines) {
  const queue = lines.map(raw => normalizeBulletLine(stripTrailing(String(raw ?? ""))));
  const out = [];
  for (let index = 0; index < queue.length; index++) {
    const line = queue[index];
    if (!line) {
      if (!out.length || out[out.length - 1] === "") continue;
      let next = index + 1;
      while (next < queue.length && !queue[next]) next++;
      // Word and rich-text editors emit every bullet as its own paragraph; the
      // separators between them must not break one list into several.
      if (LIST_LINE.test(out[out.length - 1]) && LIST_LINE.test(queue[next] || "")) continue;
      out.push("");
      continue;
    }
    if (LIST_LINE.test(line) && !LIST_LINE.test(out[out.length - 1] || "") && typeof out[out.length - 1] === "string" && out[out.length - 1] !== "") {
      out.push("");
    }
    out.push(line);
  }
  while (out.length && out[out.length - 1] === "") out.pop();
  while (out.length && out[0] === "") out.shift();
  return out.join("\n");
}

/**
 * HTML (Word / WPS / web / rich-text editors) to canonical Markdown.
 * Only structure and whitespace are rewritten; the words are never touched.
 */
export function htmlToMarkdown(html) {
  if (!String(html || "").trim()) return "";
  let doc = null;
  try {
    doc = new DOMParser().parseFromString(String(html), "text/html");
  } catch {
    return "";
  }
  const body = doc?.body;
  if (!body) return "";
  const out = [];
  renderChildren(body, out, { depth: 0 });
  return assemble(out);
}

/**
 * The single entry point used by the editor's paste handler.
 *
 * @returns {{ text: string, changed: boolean, kind: "html" | "text" | "none" }}
 */
export function normalizePaste({ html = "", text = "", convertRichText = false } = {}) {
  const rawHtml = String(html || "").trim();
  if (convertRichText === true && rawHtml) {
    let markdown = "";
    try {
      markdown = htmlToMarkdown(rawHtml);
    } catch {
      // A hostile/unexpected clipboard tree must never cost the author the
      // paste: fall back to the plain-text flavour.
      markdown = "";
    }
    const trimmed = markdown
      .split("\n")
      .map(stripTrailing)
      .join("\n")
      .replace(/\n{3,}/g, "\n\n")
      .replace(/^\n+|\n+$/g, "");
    if (trimmed) {
      // A rich clipboard that converts back to exactly what the plain-text
      // flavour already says must not be rewritten either.
      return { text: trimmed, changed: trimmed !== String(text || ""), kind: "html" };
    }
  }
  // Ordinary plain text stays byte-for-byte under the native clipboard path.
  return { text: String(text || ""), changed: false, kind: "none" };
}

