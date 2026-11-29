// Internal navigation consumes the existing Presentation heading projection.
// CM6 remains the only owner of cursor/selection/scroll.
export function headingSlug(label) {
  return String(label || "").trim().toLowerCase()
    .replace(/<[^>]*>/g, "")
    .replace(/[\[\]`*_~]/g, "")
    .replace(/[^\p{L}\p{N}\s_-]/gu, "")
    .replace(/\s+/g, "-");
}

export function anchorPosition(editor, fragment) {
  const anchor = String(fragment || "").trim();
  if (!anchor) return 0;
  const query = headingSlug(anchor);
  const counters = new Map();
  const items = (editor.getPresentation?.()?.items || [])
    .filter(item => item.renderer === "heading")
    .sort((a, b) => Number(a.source?.from) - Number(b.source?.from));
  for (const item of items) {
    const from = Number(item.data?.contentRange?.from);
    const to = Number(item.data?.contentRange?.to);
    const label = Number.isInteger(from) && Number.isInteger(to) && to >= from
      ? editor.getTextRange?.(from, to)
      : editor.getTextRange?.(item.source?.from, item.source?.to);
    const base = headingSlug(label);
    const count = counters.get(base) || 0;
    counters.set(base, count + 1);
    const slug = count ? `${base}-${count}` : base;
    if (slug === query || String(label || "").trim() === anchor) return Number(item.source?.from);
  }
  return null;
}

// Use the current document location instead of the frontend page URL. Do not
// allow schemes, absolute paths, or non-document files through local navigation.
export function relativeDocumentPath(currentPath, relative) {
  if (!currentPath || !relative || /^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(relative)) return null;
  if (relative.startsWith("/") || /^[a-z]:/i.test(relative)) return null;
  const windows = String(currentPath).includes("\\");
  const sep = windows ? "\\" : "/";
  const absolute = String(currentPath).startsWith("/");
  const parts = String(currentPath).split(/[\\/]/).slice(0, -1).filter(Boolean);
  for (const segment of String(relative).split(/[\\/]/)) {
    if (segment === "." || !segment) continue;
    if (segment === "..") {
      // Do not navigate above the drive / root of the active document.
      if (parts.length <= (windows ? 1 : 1)) return null;
      parts.pop();
    } else parts.push(segment);
  }
  return (absolute ? "/" : "") + parts.join(sep);
}
