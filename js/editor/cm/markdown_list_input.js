/**
 * Markdown editor plugin: ordered-list Enter continuation.
 *
 * GFM numbering comes from the Structure -> Presentation projection; this
 * command never reparses an entire document or normalizes existing Source.
 * The transaction is ordinary CodeMirror input and owns its Undo history.
 */
// Transient typing fallback: a just-typed Source line may not have been ACKed
// and projected by Python yet. This is an input command, not a second semantic
// parser. Only use it for unindented/simple lines outside a bounded fence scan.
function provisionalListLineAllowed(doc, line, presentation) {
  if (/^(?: {4,}|\t)/.test(line.text) || line.number > 10000) return false;
  // A still-current block projection can veto a code-like line.
  if ((presentation?.items ?? []).some(item =>
    ["code-block", "mermaid", "mindmap", "math"].includes(item.renderer)
    && item.source?.from <= line.from && item.source?.to >= line.to)) return false;
  let fenceChar = null, fenceLength = 0, rawTag = null;
  for (let index = 1; index < line.number; index++) {
    const previous = doc.line(index).text;
    if (rawTag) {
      if (new RegExp(`</${rawTag}\\s*>`, "i").test(previous)) rawTag = null;
      continue;
    }
    if (fenceChar) {
      const close = /^(?: {0,3})(`{3,}|~{3,})[ \t]*$/.exec(previous);
      if (close && close[1][0] === fenceChar && close[1].length >= fenceLength) fenceChar = null;
      continue;
    }
    const tag = /^ {0,3}<(pre|script|style)(?:\s|>)/i.exec(previous);
    if (tag && !new RegExp(`</${tag[1]}\\s*>`, "i").test(previous)) { rawTag = tag[1]; continue; }
    const open = /^(?: {0,3})(`{3,}|~{3,})/.exec(previous);
    if (open) { fenceChar = open[1][0]; fenceLength = open[1].length; }
  }
  return !fenceChar && !rawTag;
}

export function continueOrderedList(view, presentation) {
  const state = view?.state;
  if (!state?.doc || state.readOnly || view?.composing || state.selection.ranges.length !== 1) return false;
  const selection = state.selection.main;
  if (!selection.empty) return false;
  const line = state.doc.lineAt(selection.head);
  if (selection.head !== line.to) return false;

  const match = /^([ \t]*)(\d{1,9})([.)])([ \t]+)(.*)$/.exec(line.text);
  if (!match) return false;
  const marker = `${match[2]}${match[3]}`;
  // Prefer the authoritative Structure projection. A newly typed line may
  // not be committed yet, so use only a conservative input-time fallback.
  const item = presentation?.items?.find(entry =>
    entry.renderer === "list-item"
    && entry.source?.from === line.from
    && entry.data?.marker === marker
    && entry.data?.indent === match[1]
  );
  if (!item && !provisionalListLineAllowed(state.doc, line, presentation)) return false;

  const effective = /^([0-9]{1,9})([.)])$/.exec(String(item?.data?.displayMarker || marker));
  if (!effective || effective[2] !== match[3]) return false;
  const content = match[5];
  if (!content.trim()) {
    // A second Enter on an empty item exits the list with one native undo step.
    view.dispatch({
      changes: {from: line.from, to: line.to, insert: ""},
      selection: {anchor: line.from},
      scrollIntoView: true,
      userEvent: "input",
    });
    return true;
  }

  const next = String(BigInt(effective[1]) + 1n);
  const taskPrefix = item?.data?.task || /^\[[ xX]\](?:\s|$)/.test(content) ? "[ ] " : "";
  const prefix = `${match[1]}${next}${match[3]}${match[4]}${taskPrefix}`;
  view.dispatch({
    changes: {from: line.to, insert: `\n${prefix}`},
    selection: {anchor: line.to + 1 + prefix.length},
    scrollIntoView: true,
    userEvent: "input",
  });
  return true;
}
