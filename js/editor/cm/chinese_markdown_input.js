/**
 * Chinese-first Markdown typing aid / 中文 Markdown 快捷输入。
 *
 * Opt-in input *command*, NOT a Markdown dialect or Source normalization.
 * Only a completed, explicitly typed block prefix is converted to portable
 * ASCII GFM syntax. Loading, pasting and already committed Source are untouched.
 * The editor owns transactions/Undo; no shell DOM or parser patch is involved.
 */

const FULLWIDTH_NUMBERS = '０１２３４５６７８９';

/** Return a portable Markdown prefix, or null if the typed prefix is ambiguous. */
export function completedChineseMarkdownPrefix(raw) {
  const text = String(raw ?? '');
  const task = /^( {0,3})([-*+－＊＋])([ \u3000])［([ xX])］([ \u3000])$/.exec(text);
  if (task) {
    const bullet = ({ '－': '-', '＊': '*', '＋': '+' })[task[2]] || task[2];
    return `${task[1]}${bullet} [${task[4].toLowerCase()}] `;
  }
  const m = /^( {0,3})(＃{1,6}|＞|－|＊|＋|[０-９]{1,9}[．）])([ \u3000])$/.exec(text);
  if (!m) return null;
  const [, indent, marker] = m;
  if (marker[0] === '＃') return `${indent}${'#'.repeat(marker.length)} `;
  if (marker === '＞') return `${indent}> `;
  if (marker === '－') return `${indent}- `;
  if (marker === '＊') return `${indent}* `;
  if (marker === '＋') return `${indent}+ `;
  const digits = [...marker.slice(0, -1)].map(ch => FULLWIDTH_NUMBERS.indexOf(ch)).join('');
  if (!digits || digits.length > 9) return null;
  return `${indent}${digits}${marker.endsWith('．') ? '.' : ')'} `;
}

function insideCodeContext(doc, line, presentation) {
  if ((presentation?.items ?? []).some(item =>
    ['code-block', 'mermaid', 'mindmap', 'math'].includes(item.renderer)
      && item.source?.from <= line.from && item.source?.to >= line.to)) return true;
  // The presentation might lag one edit. Conservatively inspect fenced code
  // up to this line; only when an actual input shortcut is being considered.
  if (line.number > 10000) return true;
  let fence = null, fenceSize = 0, rawTag = null;
  for (let i = 1; i < line.number; i++) {
    const preceding = doc.line(i).text;
    if (rawTag) {
      if (new RegExp(`</${rawTag}\\s*>`, 'i').test(preceding)) rawTag = null;
      continue;
    }
    if (fence) {
      const closer = /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(preceding);
      if (closer && closer[1][0] === fence && closer[1].length >= fenceSize) fence = null;
      continue;
    }
    const raw = /^ {0,3}<(pre|script|style)(?:\s|>)/i.exec(preceding);
    if (raw && !new RegExp(`</${raw[1]}\\s*>`, 'i').test(preceding)) { rawTag = raw[1]; continue; }
    const opener = /^ {0,3}(`{3,}|~{3,})/.exec(preceding);
    if (opener) { fence = opener[1][0]; fenceSize = opener[1].length; }
  }
  return Boolean(fence || rawTag);
}

/**
 * A per-editor instance extension; intentionally separate from cm.config,
 * which is reserved for non-operational, declarative display configuration.
 */
export function createChineseMarkdownInput(EditorView, getPresentation = () => null, getDocumentId = () => null) {
  let enabled = false;
  let pasting = false;

  function eligible(view) {
    return enabled && !pasting && !view?.compositionStarted && !view?.composing && !view?.state?.readOnly
      && view?.state?.selection?.ranges?.length === 1
      && view.state.selection.main.empty;
  }

  function propose(view, pos, inserted = '') {
    if (!eligible(view)) return null;
    const line = view.state.doc.lineAt(pos);
    const before = view.state.doc.sliceString(line.from, pos) + inserted;
    const replacement = completedChineseMarkdownPrefix(before);
    if (replacement == null || insideCodeContext(view.state.doc, line, getPresentation())) return null;
    return { from: line.from, to: pos, insert: replacement, anchor: line.from + replacement.length };
  }

  const extension = [
    EditorView.inputHandler.of((view, from, to, inserted) => {
      // A *single typed separator* completes an explicit prefix. Multi-character
      // paste, replacement, non-collapsed selection and ongoing IME are ignored.
      if (from !== to || !/^[ \u3000]$/.test(inserted)
        || from !== view.state.selection.main.head) return false;
      const edit = propose(view, from, inserted);
      if (!edit) return false;
      view.dispatch({
        changes: { from: edit.from, to: edit.to, insert: edit.insert },
        selection: { anchor: edit.anchor },
        userEvent: 'input.type',
      });
      return true;
    }),
    EditorView.domEventHandlers({
      paste() {
        pasting = true;
        setTimeout(() => { pasting = false; }, 0);
        return false; // Native paste remains CM-owned.
      },
      compositionend(_event, view) {
        // Some IMEs commit fullwidth prefix + separator in a single composition.
        // Wait for CodeMirror's own DOM composition flush; never alter an active
        // composition or interpret arbitrary Chinese punctuation as Markdown.
        if (!enabled) return false;
        const documentId = getDocumentId();
        setTimeout(() => {
          if (!eligible(view) || !view.hasFocus || view.isDestroyed || getDocumentId() !== documentId) return;
          const head = view.state.selection.main.head;
          const edit = propose(view, head);
          if (!edit) return;
          // After-composition conversion is a separately visible edit and is
          // explicitly undoable through native CM History.
          view.dispatch({
            changes: { from: edit.from, to: edit.to, insert: edit.insert },
            selection: { anchor: edit.anchor },
            userEvent: 'input.type',
          });
        }, 0);
        return false;
      },
    }),
  ];

  return Object.freeze({ extension, setEnabled: value => { enabled = value === true; }, getEnabled: () => enabled });
}
