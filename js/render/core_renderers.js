function pairedMarkerSourceParts(item, marker) {
  const sourceFrom = Number(item?.source?.from);
  const sourceTo = Number(item?.source?.to);
  const markerLength = String(marker ?? "").length;
  if (!Number.isInteger(sourceFrom) || !Number.isInteger(sourceTo)
      || markerLength <= 0 || sourceTo - sourceFrom <= markerLength * 2) return [];
  return [
    {
      role: "syntax-marker-open",
      range: { from: sourceFrom, to: sourceFrom + markerLength },
      visibility: "on-interaction",
    },
    {
      role: "syntax-marker-close",
      range: { from: sourceTo - markerLength, to: sourceTo },
      visibility: "on-interaction",
    },
  ];
}

function labelOnlySourceParts(item, labelRange) {
  const sourceFrom = Number(item?.source?.from);
  const sourceTo = Number(item?.source?.to);
  const labelFrom = Number(labelRange?.from);
  const labelTo = Number(labelRange?.to);
  if (!Number.isInteger(sourceFrom) || !Number.isInteger(sourceTo)
      || !Number.isInteger(labelFrom) || !Number.isInteger(labelTo)
      || labelFrom < sourceFrom || labelTo > sourceTo || labelFrom >= labelTo) return [];
  const parts = [];
  if (sourceFrom < labelFrom) {
    parts.push({
      role: "syntax-marker-open",
      range: { from: sourceFrom, to: labelFrom },
      visibility: "on-interaction",
    });
  }
  if (labelTo < sourceTo) {
    parts.push({
      role: "syntax-marker-close",
      range: { from: labelTo, to: sourceTo },
      visibility: "on-interaction",
    });
  }
  return parts;
}

/**
 * Decorative syntax spans for one fenced block.
 *
 * Structure already tokenized the code (it owns fenced-code syntax) and sent a
 * small kind table plus compact `[offset, length, kindIndex]` spans relative to
 * `contentRange`. This renderer only translates those offsets into document
 * ranges and names the resulting decoration; it never parses code itself and the
 * editor backend never learns what a "keyword" is.
 */
function codeTokenSourceParts(data) {
  const tokens = Array.isArray(data?.codeTokens) ? data.codeTokens : [];
  const kinds = Array.isArray(data?.codeTokenKinds) ? data.codeTokenKinds : [];
  const contentFrom = Number(data?.contentRange?.from);
  const contentTo = Number(data?.contentRange?.to);
  if (!tokens.length || !kinds.length || !Number.isInteger(contentFrom) || !Number.isInteger(contentTo)) return [];
  const parts = [];
  for (const token of tokens) {
    if (!Array.isArray(token) || token.length < 3) continue;
    const offset = Number(token[0]);
    const length = Number(token[1]);
    const kind = String(kinds[Number(token[2])] ?? "");
    if (!kind || !Number.isInteger(offset) || !Number.isInteger(length) || offset < 0 || length <= 0) continue;
    const from = contentFrom + offset;
    const to = from + length;
    if (from < contentFrom || to > contentTo) continue;
    parts.push({ role: `syntax-${kind}`, range: { from, to }, visibility: "always" });
  }
  return parts;
}

export function fencedSourceParts(data) {
  const parts = codeTokenSourceParts(data);
  for (const [role, candidate] of [
    ["code-fence-open", data?.openingRange],
    ["code-fence-close", data?.closingRange],
  ]) {
    const from = Number(candidate?.from);
    const to = Number(candidate?.to);
    if (!Number.isInteger(from) || !Number.isInteger(to) || from >= to) continue;
    parts.push({ role, range: { from, to }, visibility: "on-interaction" });
  }
  return parts;
}

function prefixBeforeContentSourceParts(item, contentRange, role = "syntax-prefix") {
  const sourceFrom = Number(item?.source?.from);
  const contentFrom = Number(contentRange?.from);
  if (!Number.isInteger(sourceFrom) || !Number.isInteger(contentFrom) || contentFrom <= sourceFrom) return [];
  return [{
    role,
    range: { from: sourceFrom, to: contentFrom },
    visibility: "on-interaction",
  }];
}

export function registerCoreMarkdownRenderers(registry) {
  registry.register("heading", {
    decorate(data) {
      const level = Math.min(6, Math.max(1, Number(data.level) || 1));
      return {
        className: `wv-heading wv-heading-${level}`,
        attributes: { "data-structure": "heading", "data-level": String(level) },
      };
    },
    sourceParts(data, { item } = {}) {
      // Live source visibility is a Presentation rule, not a CodeMirror or CSS
      // heuristic. ATX headings hide only their prefix. Setext headings hide
      // only marker characters, never the newline, so line flow stays native.
      if (String(data?.style || "atx") === "setext") {
        const markerFrom = Number(data?.markerRange?.from);
        const markerTo = Number(data?.markerRange?.to);
        if (!Number.isInteger(markerFrom) || !Number.isInteger(markerTo) || markerFrom >= markerTo) return [];
        return [{
          role: "syntax-marker",
          range: { from: markerFrom, to: markerTo },
          visibility: "on-interaction",
        }];
      }
      const sourceFrom = Number(item?.source?.from);
      const sourceTo = Number(item?.source?.to);
      const contentFrom = Number(data?.contentRange?.from);
      if (!Number.isInteger(sourceFrom) || !Number.isInteger(sourceTo)
          || !Number.isInteger(contentFrom) || contentFrom <= sourceFrom
          || contentFrom >= sourceTo) return [];
      return [{
        role: "syntax-marker",
        range: { from: sourceFrom, to: contentFrom },
        visibility: "on-interaction",
      }];
    },
  });

  registry.register("paragraph", {
    decorate() {
      return { className: "wv-paragraph", attributes: { "data-structure": "paragraph" } };
    },
  });

  registry.register("list-item", {
    decorate() {
      return { className: "wv-list-item", attributes: { "data-structure": "list-item" } };
    },
    sourceParts(data, { item } = {}) {
      const sourceFrom = Number(item?.source?.from);
      const contentFrom = Number(data?.contentRange?.from);
      // The Source indentation is authoritative. A presentation-only mark on
      // leading *spaces* gives nested items a legible reading indent without
      // adding/removing Source characters or manipulating CM line geometry.
      // Tabs keep their native tab stop behaviour.
      const indentation = String(data?.indent ?? "");
      const markerFrom = sourceFrom + indentation.length;
      if (!Number.isInteger(sourceFrom) || !Number.isInteger(contentFrom)
          || !/^[ \t]*$/.test(indentation) || markerFrom >= contentFrom) return [];
      const parts = [];
      if (/^ +$/.test(indentation)) {
        parts.push({
          role: "list-indent-spaces",
          range: { from: sourceFrom, to: markerFrom },
          visibility: "always",
        });
      }
      // An ordered-list marker is content the reader must see: hiding `4.`
      // or `1)` removes the numbering altogether. Keep the source marker and
      // its separator visible, including when a task checkbox follows it.
      // Unordered/task bullet prefixes keep their original reveal-on-edit
      // behaviour. Structure owns the marker kind; CM stays syntax-agnostic.
      const marker = String(data?.marker ?? "");
      const ordered = /^\d+[.)]$/.test(marker);
      if (ordered && /^\d+[.)]$/.test(String(data?.displayMarker ?? ""))
          && data.displayMarker !== marker) {
        // The derived GFM number belongs to Structure; reveal Source on edit.
        parts.push({
          role: "list-number",
          range: { from: markerFrom, to: markerFrom + marker.length },
          visibility: "on-interaction",
          replacementText: String(data.displayMarker),
        });
      } else if (!ordered) {
        parts.push({
          role: "list-prefix",
          range: { from: markerFrom, to: contentFrom },
          visibility: "on-interaction",
        });
      }
      return parts;
    },
  });

  registry.register("blockquote", {
    decorate() {
      return { className: "wv-blockquote", attributes: { "data-structure": "blockquote" } };
    },
    sourceParts(data, { item } = {}) {
      const sourceFrom = Number(item?.source?.from);
      const contentFrom = Number(data?.contentRange?.from);
      if (!Number.isInteger(sourceFrom) || !Number.isInteger(contentFrom) || contentFrom <= sourceFrom) return [];
      return [{
        role: "blockquote-prefix",
        range: { from: sourceFrom, to: contentFrom },
        visibility: "on-interaction",
      }];
    },
  });

  registry.register("callout", {
    decorate(data) {
      const attributes = { "data-structure": "callout" };
      if (data.variant) attributes["data-variant"] = String(data.variant);
      return { className: "wv-callout", attributes };
    },
    sourceParts(data) {
      const parts = [];
      const ranges = [
        ["callout-header-prefix", data?.headerPrefixRange],
        ...((data?.bodyPrefixRanges ?? []).map(range => ["callout-body-prefix", range])),
      ];
      for (const [role, candidate] of ranges) {
        const from = Number(candidate?.from);
        const to = Number(candidate?.to);
        if (!Number.isInteger(from) || !Number.isInteger(to) || from >= to) continue;
        parts.push({ role, range: { from, to }, visibility: "on-interaction" });
      }
      return parts;
    },
  });

  registry.register("thematic-break", {
    create() {
      // Replacement UNITs live inside CodeMirror's inline-safe presentation
      // host. Keep the renderer root phrasing-safe and let CSS own the block
      // appearance; never smuggle block DOM into a UNIT widget.
      const rule = document.createElement("span");
      rule.className = "wv-thematic-break";
      rule.setAttribute("data-structure", "thematic-break");
      rule.setAttribute("role", "separator");
      rule.setAttribute("aria-label", "分割线（点击显示源码）");
      return rule;
    },
  });

  registry.register("strong", {
    decorate() {
      return { className: "wv-strong", attributes: { "data-structure": "strong" } };
    },
    sourceParts(data, { item } = {}) {
      return pairedMarkerSourceParts(item, data?.marker);
    },
  });

  registry.register("emphasis", {
    decorate() {
      return { className: "wv-emphasis", attributes: { "data-structure": "emphasis" } };
    },
    sourceParts(data, { item } = {}) {
      return pairedMarkerSourceParts(item, data?.marker);
    },
  });

  registry.register("strikethrough", {
    decorate() {
      return { className: "wv-strikethrough", attributes: { "data-structure": "strikethrough" } };
    },
    sourceParts(data, { item } = {}) {
      return pairedMarkerSourceParts(item, data?.marker);
    },
  });

  registry.register("link", {
    decorate(data) {
      const attributes = { "data-structure": "link" };
      if (data.href) attributes["data-href"] = String(data.href);
      return { className: "wv-link", attributes };
    },
    sourceParts(data, { item } = {}) {
      return labelOnlySourceParts(item, data?.labelRange);
    },
  });

  registry.register("autolink", {
    decorate(data) {
      const attributes = { "data-structure": "autolink" };
      if (data.href) attributes["data-href"] = String(data.href);
      return { className: "wv-autolink", attributes };
    },
    sourceParts(data, { item } = {}) {
      return labelOnlySourceParts(item, data?.labelRange);
    },
  });

  registry.register("link-definition", {
    decorate(data) {
      const attributes = { "data-structure": "link-definition" };
      if (data.href) attributes["data-href"] = String(data.href);
      return { className: "wv-link-definition", attributes };
    },
  });

  registry.register("footnote-reference", {
    decorate(data) {
      const attributes = { "data-structure": "footnote-reference" };
      if (data.label) attributes["data-label"] = String(data.label);
      return { className: "wv-footnote-reference", attributes };
    },
    sourceParts(data, { item } = {}) {
      return labelOnlySourceParts(item, data?.labelRange);
    },
  });

  registry.register("footnote-definition", {
    decorate(data) {
      const attributes = { "data-structure": "footnote-definition" };
      if (data.label) attributes["data-label"] = String(data.label);
      return { className: "wv-footnote-definition", attributes };
    },
    sourceParts(data, { item } = {}) {
      return prefixBeforeContentSourceParts(item, data?.contentRange, "footnote-prefix");
    },
  });

  registry.register("code-inline", {
    decorate() {
      return { className: "wv-code-inline", attributes: { "data-structure": "code-inline" } };
    },
    sourceParts(data, { item } = {}) {
      return pairedMarkerSourceParts(item, data?.marker);
    },
  });

  registry.register("code-block", {
    decorate(data) {
      const attributes = { "data-structure": "code-block" };
      if (data.language) attributes["data-language"] = String(data.language);
      return { className: "wv-code-block", attributes };
    },
    sourceParts(data) {
      return fencedSourceParts(data);
    },
  });



  registry.register("image", {
    create(data) {
      const figure = document.createElement("span");
      figure.className = "wv-image-view";

      const image = document.createElement("img");
      image.className = "wv-image";
      image.alt = String(data.alt ?? "");
      image.draggable = false;
      image.decoding = "async";

      const originalSource = String(data.src ?? "").trim();
      const source = String(data.resolvedSrc ?? originalSource).trim();
      const allowedScheme = /^(?:https?:|data:image\/|blob:)/i.test(source);
      const sameOriginResource = /^(?:\/public\/|\/resource\/)/.test(source);
      const browserResolvable = Boolean(source && (allowedScheme || sameOriginResource));
      if (browserResolvable) image.src = source;
      if (data.title) image.title = String(data.title);

      const fallback = document.createElement("span");
      fallback.className = "wv-image-fallback";
      fallback.textContent = image.alt || originalSource || "image";
      fallback.hidden = Boolean(browserResolvable);

      image.addEventListener("error", () => {
        image.hidden = true;
        fallback.hidden = false;
        figure.classList.add("is-error");
      });

      figure.append(image, fallback);
      if (image.alt.trim()) {
        const caption = document.createElement("span");
        caption.className = "wv-image-caption";
        caption.textContent = image.alt;
        figure.append(caption);
      }
      return figure;
    },
  });

  registry.register("task-checkbox", {
    create(data) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "wv-task-checkbox";
      const checked = Boolean(data.checked);
      button.setAttribute("role", "checkbox");
      button.setAttribute("aria-checked", checked ? "true" : "false");
      button.setAttribute("aria-label", checked ? "标记为未完成" : "标记为已完成");
      button.textContent = checked ? "✓" : "";
      return button;
    },
  });
}
