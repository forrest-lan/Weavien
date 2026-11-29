import {
  EditorState,
  EditorView,
  Transaction,
  autocompletion,
  bracketMatching,
  closeBrackets,
  closeBracketsKeymap,
  completionKeymap,
  crosshairCursor,
  defaultHighlightStyle,
  defaultKeymap,
  drawSelection,
  dropCursor,
  foldKeymap,
  highlightActiveLine,
  highlightSelectionMatches,
  highlightSpecialChars,
  history,
  historyKeymap,
  indentOnInput,
  keymap,
  lintKeymap,
  rectangularSelection,
  undo as cmUndo,
  redo as cmRedo,
  undoDepth,
  redoDepth,
  searchKeymap,
  openSearchPanel,
  closeSearchPanel,
  syntaxHighlighting,
} from "../../../public/codemirror/codemirror.bundle.js";

import { WorkingJournal } from "./working_journal.js";
import { CodeMirrorRenderBackend } from "./render_backend.js";
import { createLinkClickExtension, createReadableSelectionExtension } from "./link_selection_interactions.js";
import { CmConfigAPI } from "./cm_config_api.js";
import { continueOrderedList } from "./markdown_list_input.js";
import { createChineseMarkdownInput } from "./chinese_markdown_input.js";

function editorBaseSetup(renderBackend, chineseMarkdownInput, client) {
  // Mirrors the standard CodeMirror setup except line-number/fold gutters. Gutters are
  // opt-in interface capabilities, not CSS tricks.
  return [
    highlightSpecialChars(),
    history(),
    drawSelection(),
    dropCursor(),
    EditorState.allowMultipleSelections.of(true),
    indentOnInput(),
    chineseMarkdownInput.extension,
    syntaxHighlighting(defaultHighlightStyle, { fallback: true }),
    bracketMatching(),
    closeBrackets(),
    autocompletion(),
    rectangularSelection(),
    crosshairCursor(),
    highlightActiveLine(),
    highlightSelectionMatches(),
    keymap.of([
      ...closeBracketsKeymap,
      {key: "Enter", run: view => continueOrderedList(view, renderBackend?.currentPresentation)},
      ...defaultKeymap,
      ...searchKeymap,
      ...historyKeymap,
      ...foldKeymap,
      ...completionKeymap,
      ...lintKeymap,
    ]),
  ];
}

function randomId() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID();
  return `tx-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function changesToMutations(changes) {
  const mutations = [];
  changes.iterChanges((fromA, toA, _fromB, _toB, inserted) => {
    const text = inserted.toString();
    let op = "replace";
    if (fromA === toA) op = "insert";
    else if (!text) op = "delete";
    mutations.push({ op, range: { from: fromA, to: toA }, text });
  });
  return mutations;
}

function mutationsToChanges(mutations, documentLength) {
  return (mutations ?? []).map(mutation => {
    const from = Number(mutation?.range?.from);
    const to = Number(mutation?.range?.to);
    if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from || to > documentLength) {
      throw new RangeError("invalid mutation range");
    }
    const op = String(mutation?.op || "replace");
    const insert = op === "delete" ? "" : String(mutation?.text ?? "");
    return { from, to, insert };
  }).sort((a, b) => a.from - b.from || a.to - b.to);
}

function normalizeBehavior(value, fallbackDelay) {
  const commit = value?.commit ?? {};
  const mode = ["debounce", "immediate", "explicit"].includes(commit.mode)
    ? commit.mode
    : "debounce";
  const delayMs = Number.isFinite(Number(commit.delayMs))
    ? Math.max(0, Number(commit.delayMs))
    : fallbackDelay;
  return {
    commit: { mode, delayMs },
    presentation: {
      exactRevision: value?.presentation?.exactRevision !== false,
    },
  };
}


export class WeavienEditorClient extends EventTarget {
  constructor({ parent, protocol, renderBackend, runtime = null, tempViewManager = null, commitDelay = 120 }) {
    super();
    this.parent = parent;
    this.protocol = protocol;
    this.renderBackend = renderBackend;
    this.runtime = runtime;
    this.tempViewManager = tempViewManager;
    this.fallbackCommitDelay = commitDelay;
    this.behavior = normalizeBehavior(null, commitDelay);

    this.view = null;
    this.documentId = null;
    this.presentation = null;
    this.journal = new WorkingJournal(0);

    this._commitPromise = null;
    this._presentationRequest = null;
    this._interactionPromise = null;
    this._flushTimer = null;
    this._suppressChangeCapture = false;
    this._capturedOrigin = null;
    this._commitBlocked = false;
    this._intentWaiters = new Map();
    this._configApi = new CmConfigAPI();
    this._chineseMarkdownInput = createChineseMarkdownInput(EditorView, () => this.renderBackend?.currentPresentation, () => this.documentId);
    this.config = Object.freeze({
      apply: options => this._configApi.apply(options),
      get: () => this._configApi.get(),
      capabilities: () => this._configApi.capabilities(),
    });

    this.renderBackend?.setIntentHandler?.(intent => {
      void this.handleIntent(intent).catch(error => this._emit("error", { error }));
    });
    this.tempViewManager?.setHandlers?.({
      // TempView carries only transient UI/data. Runtime authority (revision,
      // item identity and source range) is rebound here at action time.
      onApply: proposal => this._requestTempDocumentIntent(proposal),
      onRevealSource: proposal => this._requestTempViewIntent(proposal),
      onMount: ({ intent, dom }) => this.renderBackend.openTempView?.(this.view, intent, dom)
        ?? { ok: false, reason: "temp_inline_host_unavailable" },
      onUnmount: () => this.renderBackend.closeTempView?.(this.view),
      onEvent: (type, detail) => this._emit(`temp.${type}`, detail),
    });
  }

  async start() {
    const behaviorResponse = await this.protocol.behavior();
    if (behaviorResponse?.ok && behaviorResponse.behavior) {
      this.behavior = normalizeBehavior(behaviorResponse.behavior, this.fallbackCommitDelay);
    }
    this._emit("behavior.ready", { behavior: this.behavior });

    const response = await this.protocol.snapshot();
    if (!response?.ok) throw new Error(response?.error || "snapshot failed");
    const snapshot = response.snapshot;
    this.documentId = snapshot.documentId;
    this.journal.reset(snapshot.revision);

    this.view = new EditorView({
      state: EditorState.create({
        doc: snapshot.text,
        extensions: [
          editorBaseSetup(this.renderBackend, this._chineseMarkdownInput, this),
          createLinkClickExtension(undefined, target => { this._emit("link.navigate", { target }); return true; }),
          createReadableSelectionExtension(() => this.renderBackend?.currentPresentation),
          this._configApi.extension(),
          this.renderBackend.extension(),
          EditorView.updateListener.of(update => this._onUpdate(update)),
        ],
      }),
      parent: this.parent,
    });
    this._configApi.attach(this.view);
    this._emit("document.ready", { snapshot });
    await this._refreshPresentationIfStable();
    return this;
  }

  /** Explicit typing behavior. Not a cm.config visual setting or Source normalization. */
  setChineseMarkdownInput(enabled) { this._chineseMarkdownInput.setEnabled(enabled); }

  /** Public operations reuse the same CM History as the existing keymap. */
  undo() { return this.view ? cmUndo(this.view) : false; }
  redo() { return this.view ? cmRedo(this.view) : false; }

  /** Host hit-target boundary: exclude widget inputs and transient editors. */
  isEditingTarget(target) {
    const content = this.view?.contentDOM;
    if (!content || !target || !content.contains(target)) return false;
    const element = target.nodeType === 3 ? target.parentElement : target;
    return !element?.closest?.("input, textarea, select, button") &&
      element?.closest?.('[contenteditable]') === content;
  }

  isComposing() { return Boolean(this.view?.composing); }

  /** Native search owns queries/highlights/replacement transactions. */
  openSearch({ replace = false } = {}) {
    if (!this.view || this.tempViewManager?.isOpen) return false;
    const opened = openSearchPanel(this.view);
    if (opened) {
      const field = this.view.dom.querySelector(`input[name="${replace ? "replace" : "search"}"]`);
      field?.focus();
      field?.select();
    }
    return opened;
  }

  /** Read current command availability; no separate history or state cache. */
  getHistoryState() {
    const state = this.view?.state;
    return {
      canUndo: Boolean(state && !state.readOnly && undoDepth(state) > 0),
      canRedo: Boolean(state && !state.readOnly && redoDepth(state) > 0),
    };
  }

  getText() { return this.view?.state.doc.toString() ?? ""; }
  getDocumentLength() { return this.view?.state.doc.length ?? 0; }
  /**
   * Bounded read capability. Copying the whole working copy merely to inspect a
   * selection or a nearby window is O(n) per action; callers that need a small
   * window must be able to ask for exactly that window.
   */
  getTextRange(from, to) {
    const doc = this.view?.state.doc;
    if (!doc) return "";
    const start = Math.max(0, Math.min(doc.length, Number(from) || 0));
    const end = Math.max(start, Math.min(doc.length, Number(to) || start));
    return doc.sliceString(start, end);
  }
  /**
   * Line-structure query. Formatting commands need the line bounds around a
   * selection, not the whole document; CodeMirror owns line structure, so it
   * answers this directly instead of the shell scanning a text copy.
   */
  getLineBounds(offset) {
    const doc = this.view?.state.doc;
    if (!doc) return { from: 0, to: 0 };
    const pos = Math.max(0, Math.min(doc.length, Number(offset) || 0));
    const line = doc.lineAt(pos);
    return { from: line.from, to: line.to };
  }
  /**
   * Line-number lookup for shell actions that address a position the author
   * typed (e.g. "insert at line 12"). Out-of-range line numbers answer NaN so
   * the caller can report an honest failure instead of clamping silently.
   */
  getLineStart(lineNumber) {
    const doc = this.view?.state.doc;
    if (!doc) return NaN;
    const number = Math.trunc(Number(lineNumber));
    if (!Number.isFinite(number) || number < 1 || number > doc.lines) return NaN;
    return doc.line(number).from;
  }
  getDocumentMetrics() {
    const doc = this.view?.state.doc;
    if (!doc) return { characters: 0, lines: 1 };
    const lines = Number(doc.lines || 1);
    return { characters: Math.max(0, Number(doc.length || 0) - Math.max(0, lines - 1)), lines };
  }
  getRevision() { return this.journal.confirmedRevision; }
  getDocumentState() {
    return {
      documentId: this.documentId,
      revision: this.getRevision(),
      offsetSpace: "utf16",
      sourceStable: Boolean(this.view && !this._commitBlocked && this.journal.isSourceStable),
    };
  }

  // Proposal coordinates use the same UTF-16 transport contract as Commit.
  // Validate only: never map, round or repair an external target.
  isValidSourceRange(range) {
    const length = this.getDocumentLength();
    if (!this.view || !Number.isSafeInteger(range?.from) || !Number.isSafeInteger(range?.to)
      || range.from < 0 || range.to < range.from || range.to > length) return false;
    const boundary = offset => {
      if (offset === 0 || offset === length) return true;
      const pair = this.getTextRange(offset - 1, offset + 1);
      const before = pair.charCodeAt(0), after = pair.charCodeAt(1);
      return !(before >= 0xd800 && before <= 0xdbff && after >= 0xdc00 && after <= 0xdfff);
    };
    return boundary(range.from) && boundary(range.to);
  }

  validateProposal(proposal, { mode = "replace", range = null } = {}) {
    const reject = reason => ({ ok: false, reason });
    const state = this.getDocumentState();
    if (this.view?.state.readOnly) return reject("read_only");
    if (!proposal || proposal.invalidated) return reject("proposal_invalidated");
    if (!state.documentId || proposal.documentId !== state.documentId) return reject("document_mismatch");
    if (!Number.isSafeInteger(proposal.revision) || proposal.revision !== state.revision) return reject("revision_mismatch");
    if (!proposal.sourceStable || !state.sourceStable) return reject("uncommitted_edits");
    if (proposal.offsetSpace !== state.offsetSpace) return reject("offset_space_mismatch");
    if (proposal.resultComplete !== true) return reject("result_incomplete");
    if (!this.isValidSourceRange(proposal.range) || !this.isValidSourceRange(proposal.insertRange)) return reject("invalid_range");
    if (proposal.scope === "selection") {
      if (proposal.targetType === "insertion") {
        if (mode === "replace" || proposal.range.from !== proposal.range.to
          || proposal.range.from !== proposal.insertRange.from || proposal.insertRange.from !== proposal.insertRange.to) {
          return reject("invalid_insertion_anchor");
        }
      } else if (proposal.range.from === proposal.range.to || typeof proposal.sourceAtOpen !== "string"
        || this.getTextRange(proposal.range.from, proposal.range.to) !== proposal.sourceAtOpen) return reject("target_changed");
    } else if (proposal.scope !== "document" || proposal.range.from !== 0
      || proposal.range.to !== this.getDocumentLength()) return reject("target_changed");
    if (mode === "replace") {
      if (proposal.scope === "document" && (proposal.documentTruncated !== false || proposal.contextComplete !== true)) return reject("document_context_incomplete");
      if (range && (range.from !== proposal.range.from || range.to !== proposal.range.to)) return reject("target_changed");
      return { ok: true, range: { ...proposal.range } };
    }
    if (mode !== "insert" && mode !== "insert-at") return reject("invalid_operation");
    const target = mode === "insert" ? proposal.insertRange : range;
    if (!this.isValidSourceRange(target) || target.from !== target.to) return reject("invalid_range");
    return { ok: true, range: { ...target } };
  }
  getPresentation() { return this.presentation; }
  getJournal() { return this.journal.summary(); }
  getSelection() {
    const selection = this.view?.state.selection.main;
    return selection ? { from: selection.from, to: selection.to, anchor: selection.anchor, head: selection.head } : null;
  }

  async loadSnapshot(snapshot) {
    if (!this.view) throw new Error("editor is not started");
    if (!snapshot?.documentId || !Number.isInteger(Number(snapshot?.revision))) throw new Error("invalid snapshot");
    closeSearchPanel(this.view);
    this._presentationRequest = null;
    // A pending intent belongs to the Source being replaced and can never be
    // answered now; settle it rather than leaving its awaiter pending forever.
    this._settleAllIntentWaiters({ ok: false, reason: "document_switched" });
    this.tempViewManager?.dispose?.("document-open");
    this.renderBackend.clear?.(this.view);
    this._commitBlocked = false;
    this.presentation = null;
    this.documentId = snapshot.documentId;
    this.journal.reset(Number(snapshot.revision));
    this._suppressChangeCapture = true;
    try {
      this.view.dispatch({
        changes: { from: 0, to: this.view.state.doc.length, insert: String(snapshot.text ?? "") },
        selection: { anchor: 0 },
        annotations: Transaction.addToHistory.of(false),
      });
    } finally {
      this._suppressChangeCapture = false;
    }
    this._emit("document.ready", { snapshot });
    await this._refreshPresentationIfStable();
    return snapshot;
  }

  setSelection(selection) {
    if (!this.view) return;
    this.view.dispatch({ selection: { anchor: selection.anchor ?? selection.from, head: selection.head ?? selection.to ?? selection.from } });
  }

  /**
   * Explicit user navigation API. Unlike setSelection(), navigation is allowed
   * to ask CodeMirror to bring the target selection into the viewport. It does
   * not force focus, and it is intentionally separate from source.reveal.
   */
  navigateTo(selection) {
    if (!this.view) return false;
    const anchor = selection?.anchor ?? selection?.from;
    const head = selection?.head ?? selection?.to ?? anchor;
    if (!Number.isInteger(Number(anchor)) || !Number.isInteger(Number(head))) return false;
    const docLength = this.view.state.doc.length;
    const safeAnchor = Math.max(0, Math.min(docLength, Number(anchor)));
    const safeHead = Math.max(0, Math.min(docLength, Number(head)));
    this.view.dispatch({
      selection: { anchor: safeAnchor, head: safeHead },
      scrollIntoView: true,
    });
    this._emit("navigation", { selection: { anchor: safeAnchor, head: safeHead } });
    return true;
  }

  /**
   * Shell-level focus handoff. CodeMirror still owns selection, cursor, scroll
   * and measurement; focusing only returns keyboard input to the editor.
   */
  focus() {
    if (!this.view) return false;
    this.view.focus();
    return true;
  }

  /** Read-only editor-coordinate adapter for dropping external assets. */
  positionFromPoint(point) {
    if (!this.view || !Number.isFinite(point?.x) || !Number.isFinite(point?.y)) return null;
    const pos = this.view.posAtCoords({ x: point.x, y: point.y });
    return Number.isInteger(pos) ? pos : null;
  }

  applyChanges(changes, { origin = "external" } = {}) {
    if (!this.view) throw new Error("editor is not started");
    const previousOrigin = this._capturedOrigin;
    this._capturedOrigin = String(origin || "external");
    try {
      this.view.dispatch({ changes });
    } finally {
      this._capturedOrigin = previousOrigin;
    }
    this._emit("document.external-change", { origin });
  }

  applyMutations(mutations, { origin = "external" } = {}) {
    if (!this.view) throw new Error("editor is not started");
    const changes = mutationsToChanges(mutations, this.view.state.doc.length);
    if (!changes.length) return;
    this.applyChanges(changes, { origin });
  }

  /**
   * Withdraw the newest local operation that has not entered an inflight commit.
   * This is a transaction-level cancel API, separate from CodeMirror's native
   * user-facing undo/redo history.
   */
  revertLastPending() {
    if (!this.view) return false;
    const entry = this.journal.revertLastPending();
    if (!entry) return false;

    this._suppressChangeCapture = true;
    try {
      this.view.dispatch({
        changes: entry.inverse,
        annotations: Transaction.addToHistory.of(false),
      });
    } finally {
      this._suppressChangeCapture = false;
    }
    this._emit("journal.reverted", { operationId: entry.id, journal: this.journal.summary() });

    if (!this.journal.hasPending && !this.journal.hasInflight) {
      void this._refreshPresentationIfStable();
      void this._drainInteractionQueue();
    }
    return true;
  }


  async _currentTempIntent(proposal, scope) {
    if (!this.view) return { ok: false, reason: "editor_unavailable" };

    // A TempView is an editor client for one structured range. Before it can
    // create a view/document intent, rejoin the latest confirmed snapshot.
    if (!this.journal.isSourceStable) {
      try {
        await this.flush();
      } catch (error) {
        return { ok: false, reason: "temp_view_commit_failed", error };
      }
    }
    if (!this.journal.isSourceStable || !this.presentation
        || Number(this.presentation.revision) !== this.journal.confirmedRevision
        || Number(this.journal.presentationRevision) !== this.journal.confirmedRevision) {
      return { ok: false, reason: "temp_view_requires_confirmed_presentation" };
    }

    const live = this.renderBackend.getTempView?.(this.view);
    if (!live?.range) return { ok: false, reason: "temp_view_not_mounted" };

    // IDs may be regenerated by parsing. Rebind by the structural contract:
    // current renderer + current mapped source range.
    const item = (this.presentation.items ?? []).find(candidate => {
      const source = candidate?.source;
      return String(candidate?.renderer || "") === String(live.renderer || "")
        && Number(source?.from) === Number(live.range.from)
        && Number(source?.to) === Number(live.range.to);
    }) ?? null;
    if (!item) return { ok: false, reason: "temp_view_target_stale" };

    return {
      ok: true,
      intent: {
        type: String(proposal?.type || ""),
        scope: String(scope || proposal?.scope || "document"),
        itemId: String(item.id || ""),
        renderer: String(item.renderer || ""),
        source: { ...(item.source ?? {}) },
        revision: Number(this.presentation.revision),
        data: { ...(proposal?.data ?? {}) },
      },
    };
  }

  async _requestTempDocumentIntent(proposal) {
    const rebound = await this._currentTempIntent(proposal, "document");
    if (!rebound.ok) return rebound;
    return this.requestDocumentIntent(rebound.intent);
  }

  async _requestTempViewIntent(proposal) {
    const rebound = await this._currentTempIntent(proposal, "view");
    if (!rebound.ok) return rebound;
    const accepted = await this.handleIntent(rebound.intent);
    return accepted ? { ok: true } : { ok: false, reason: "interaction_rejected" };
  }

  async requestDocumentIntent(intent) {
    const requestId = randomId();
    const promise = new Promise(resolve => {
      this._intentWaiters.set(requestId, resolve);
    });
    const accepted = await this.handleIntent({ ...intent, requestId, scope: "document" });
    if (!accepted) {
      this._settleIntentWaiter(requestId, { ok: false, reason: "interaction_rejected" });
    }
    return promise;
  }


  async handleIntent(intent) {
    if (!this.view) return false;

    console.debug("[Weavien interaction receive]", {
      intent,
      confirmedRevision: this.journal.confirmedRevision,
      presentationRevision: this.presentation?.revision ?? null,
      journal: this.journal.summary(),
    });

    if (String(intent?.scope || "document") === "view") {
      const revisionMatches = Number(intent?.revision) === this.journal.presentationRevision;
      const anchor = this.journal.currentRangeFromPresentation(intent?.source);
      if (!revisionMatches || !anchor) {
        const reason = !revisionMatches ? "presentation_revision_mismatch" : "invalid_anchor";
        this._emit("interaction.rejected", { intent, reason });
        return false;
      }

      if (String(intent?.type || "") === "temp.open") {
        // A temporary editor must open against a confirmed semantic snapshot,
        // but a human click should not be rejected merely because the debounce
        // window is still pending. Flush first, then rebind by mapped range and
        // renderer against the fresh confirmed Presentation.
        if (!this.journal.isSourceStable) {
          try {
            await this.flush();
          } catch (error) {
            this._emit("interaction.rejected", { intent, reason: "temp_view_commit_failed", error });
            return false;
          }
        }
        if (!this.journal.isSourceStable || !this.presentation
            || Number(this.presentation.revision) !== this.journal.confirmedRevision) {
          this._emit("interaction.rejected", { intent, reason: "temp_view_requires_confirmed_presentation" });
          return false;
        }
        const item = (this.presentation.items ?? []).find(candidate => {
          const source = candidate?.source;
          return String(candidate?.renderer || "") === String(intent?.renderer || "")
            && Number(source?.from) === anchor.from
            && Number(source?.to) === anchor.to;
        }) ?? null;
        if (!item) {
          this._emit("interaction.rejected", { intent, reason: "temp_view_target_stale" });
          return false;
        }
        const openIntent = {
          ...intent,
          itemId: item.id,
          renderer: item.renderer,
          source: { ...item.source },
          data: { ...(item.data ?? {}) },
          revision: this.presentation.revision,
        };
        const result = this.tempViewManager?.open?.(openIntent)
          ?? { ok: false, reason: "temp_view_unavailable" };
        if (!result.ok) {
          this._emit("interaction.rejected", { intent: openIntent, reason: result.reason || "temp_view_rejected" });
          return false;
        }
        return true;
      }

      const result = this.renderBackend.handleViewIntent?.(this.view, intent, { range: anchor })
        ?? { handled: false, ok: false, reason: "view_intent_unavailable" };
      if (!result.handled || !result.ok) {
        this._emit("interaction.rejected", { intent, reason: result.reason || "view_intent_rejected" });
        return false;
      }
      this._emit("source.revealed", { intent, range: result.range });
      return true;
    }

    // Presentation may be visually mapped across uncommitted edits. Accept the
    // click only if it came from the presentation revision we are currently
    // carrying, then anchor it to the current CM working-copy range.
    const revisionMatches = Number(intent?.revision) === this.journal.presentationRevision;
    const anchorValid = Boolean(this.journal.currentRangeFromPresentation(intent?.source));
    const queued = this.journal.bindIntent(intent);
    if (!queued) {
      const reason = !revisionMatches
        ? "presentation_revision_mismatch"
        : (!anchorValid ? "invalid_anchor" : "interaction_bind_failed");
      console.warn("[Weavien interaction gate rejected]", {
        reason,
        intent,
        confirmedRevision: this.journal.confirmedRevision,
        presentationRevision: this.presentation?.revision ?? null,
        journalPresentationRevision: this.journal.presentationRevision,
        journal: this.journal.summary(),
      });
      this._emit("interaction.rejected", { intent, reason });
      this._settleIntentWaiter(intent?.requestId, { ok: false, reason });
      return false;
    }

    console.debug("[Weavien interaction queued]", { intent: queued, journal: this.journal.summary() });
    this._emit("interaction.queued", { intent: queued, journal: this.journal.summary() });

    // Do not reject clicks just because text is pending. Commit current edits,
    // obtain a fresh presentation, and replay the semantic intent there.
    if (this.journal.hasPending && !this.journal.hasInflight && !this._commitBlocked) {
      void this.flush().catch(error => this._emit("error", { error }));
    }
    void this._drainInteractionQueue();
    return true;
  }

  async flush() {
    if (this._flushTimer) {
      clearTimeout(this._flushTimer);
      this._flushTimer = null;
    }
    if (this._commitBlocked) return null;
    if (this.journal.hasInflight || !this.journal.hasPending) return this._commitPromise;

    const batch = this.journal.beginCommit();
    if (!batch) return null;
    if (batch.empty) {
      this._emit("journal.squashed", { journal: this.journal.summary() });
      await this._refreshPresentationIfStable();
      void this._drainInteractionQueue();
      return null;
    }

    const mutations = changesToMutations(batch.changes);
    const transactionId = randomId();
    const payload = {
      documentId: this.documentId,
      baseRevision: batch.baseRevision,
      transactionId,
      origin: batch.origin,
      mutations,
    };

    this._emit("commit.begin", { payload, journal: this.journal.summary() });
    this._commitPromise = this.protocol.commit(payload)
      .then(async response => {
        const ack = response?.ack;
        if (!response?.ok || !ack?.ok) {
          this.journal.rejectInflight();
          this._commitBlocked = true;
          // Draining is blocked from here on, so a queued semantic intent can no
          // longer be answered. Settle its awaiter instead of leaving a TempView
          // apply permanently busy.
          this._settleAllIntentWaiters({ ok: false, reason: "commit_conflict" });
          this._emit("commit.conflict", { response, payload, journal: this.journal.summary() });
          throw new Error(ack?.reason || response?.error || "commit failed");
        }
        this.journal.acknowledge(ack.revision);
        this._emit("commit.ack", { ack, journal: this.journal.summary() });
        return ack;
      })
      .finally(async () => {
        this._commitPromise = null;
        if (this._commitBlocked) return;
        if (this.journal.hasPending) {
          this._scheduleCommitForPolicy();
        } else {
          await this._refreshPresentationIfStable();
          void this._drainInteractionQueue();
        }
      });

    return this._commitPromise;
  }

  _onUpdate(update) {
    const previousTemp = update.startState.field(this.renderBackend.tempField, false);
    if (previousTemp && !this.renderBackend.getTempView(this.view)) {
      // CM fields update synchronously; renderer cleanup must run after the
      // dispatch finishes. DOM identity prevents an old exit closing a new Block.
      queueMicrotask(() => {
        if (this.renderBackend.getTempView(this.view)) return;
        this.tempViewManager?.dispose?.("source-invalidated", { dom: previousTemp.dom });
      });
    }

    if (this._suppressChangeCapture || !update.docChanged) {
      if (update.selectionSet) {
        const selection = this.getSelection();
        this._emit("selection.change", { selection });
        if (this.journal.isSourceStable
            && this.presentation
            && Number(this.presentation.revision) === this.journal.confirmedRevision) {
          const presentation = this.presentation;
          queueMicrotask(() => {
            if (!this.view || !this.journal.isSourceStable) return;
            if (this.presentation !== presentation) return;
            this.renderBackend.syncInteractionVisibility?.(this.view, this.getSelection(), presentation);
          });
        }
      }
      return;
    }

    const origin = this._capturedOrigin || "editor";
    // A request predating local edits cannot be reused after edit/undo at the
    // same confirmed revision. This tracks I/O ownership, not Source versions.
    this._presentationRequest = null;
    const entry = this.journal.record(update.changes, update.startState.doc, { origin });
    if (!entry) return;

    this._emit("document.change", {
      baseRevision: this.journal.confirmedRevision,
      origin,
      operationId: entry.id,
      textLength: update.state.doc.length,
      journal: this.journal.summary(),
    });
    this._scheduleCommitForPolicy();
  }

  _scheduleCommitForPolicy() {
    if (this._commitBlocked || !this.journal.hasPending) return;
    const policy = this.behavior.commit;
    if (policy.mode === "explicit") return;
    this._scheduleFlush(policy.mode === "immediate" ? 0 : policy.delayMs);
  }

  _scheduleFlush(delay) {
    if (this._flushTimer) clearTimeout(this._flushTimer);
    this._flushTimer = setTimeout(() => {
      this._flushTimer = null;
      void this.flush().catch(error => this._emit("error", { error }));
    }, Math.max(0, Number(delay) || 0));
  }

  /** Explicit invalidation for changed projection inputs, including plugins.
   * Always requests a fresh projection, even at the same Source revision. */
  refreshPresentation() {
    return this._refreshPresentationIfStable({ force: true });
  }

  _refreshPresentationIfStable({ force = false } = {}) {
    if (!this.view || !this.journal.isSourceStable || this._commitBlocked) return;
    const requestedRevision = this.journal.confirmedRevision;
    const requestedDocumentId = this.documentId;
    const pending = this._presentationRequest;
    if (!force && pending?.revision === requestedRevision && pending.documentId === requestedDocumentId) return pending.promise;
    const request = { revision: requestedRevision, documentId: requestedDocumentId, promise: null };
    this._presentationRequest = request;
    request.promise = this._fetchPresentation(request).finally(() => {
      if (this._presentationRequest === request) this._presentationRequest = null;
    });
    return request.promise;
  }

  async _fetchPresentation(request) {
    const requestedRevision = request.revision;
    const requestedDocumentId = request.documentId;
    const response = await this.protocol.presentation(requestedRevision, requestedDocumentId);
    if (this._presentationRequest !== request) return;
    if (!this.view || !this.journal.isSourceStable || this._commitBlocked) return;
    if (this.journal.confirmedRevision !== requestedRevision) return;
    // A projection request may return after a tab switch; a same-numbered
    // revision in another Source must never be applied to this one.
    if (String(this.documentId) !== String(requestedDocumentId)) return;

    const update = response?.presentation;
    if (!response?.ok || !update) return;
    if (update.documentId && String(update.documentId) !== String(requestedDocumentId)) return;
    if (this.behavior.presentation.exactRevision && update.revision !== requestedRevision) return;

    this.presentation = update;
    this.journal.bindPresentation(update.revision);
    this.renderBackend.apply(this.view, update);
    this._emit("presentation.update", { presentation: update });
    void this._drainInteractionQueue();
  }

  async _drainInteractionQueue() {
    if (!this.view || this.journal.hasResolvingInteraction || !this.journal.isSourceStable || this._commitBlocked) return;
    if (!this.presentation || Number(this.presentation.revision) !== this.journal.confirmedRevision) return;

    const target = this.journal.beginInteraction(this.presentation);
    console.debug("[Weavien interaction resolve target]", {
      confirmedRevision: this.journal.confirmedRevision,
      presentationRevision: this.presentation?.revision ?? null,
      target,
      journal: this.journal.summary(),
    });
    if (!target) return;
    if (!target.item) {
      const dropped = this.journal.rejectInteraction(target.entry.id);
      this._emit("interaction.rejected", { intent: dropped, reason: "interaction_target_stale" });
      this._settleIntentWaiter(dropped?.requestId, { ok: false, reason: "interaction_target_stale" });
      if (this.journal.hasInteractions) queueMicrotask(() => void this._drainInteractionQueue());
      return;
    }

    const revision = this.journal.confirmedRevision;
    const payload = {
      documentId: this.documentId,
      revision,
      type: target.entry.type,
      itemId: String(target.item.id || ""),
      data: { ...(target.entry.data ?? {}), ...(target.item.data ?? {}) },
    };

    console.debug("[Weavien interaction protocol begin]", payload);
    this._emit("interaction.begin", { intent: payload });
    this._interactionPromise = this.protocol.resolveInteraction(payload);
    let retryDeferred = false;
    try {
      const response = await this._interactionPromise;
      console.debug("[Weavien interaction protocol result]", response);

      // Human editing never waits for semantic resolution. If the working copy
      // advanced, return the intent to queued state and rebind after the next ACK.
      if (!this.journal.isSourceStable || this.journal.confirmedRevision !== revision) {
        this.journal.deferInteraction(target.entry.id);
        this._emit("interaction.deferred", { intent: payload, reason: "working_copy_advanced" });
        return;
      }
      if (!response?.ok || !response?.resolution) {
        const dropped = this.journal.rejectInteraction(target.entry.id);
        const reason = response?.error || "interaction_failed";
        this._emit("interaction.rejected", { intent: dropped, reason });
        this._settleIntentWaiter(dropped?.requestId, { ok: false, reason });
        return;
      }

      const resolution = response.resolution;
      // Resolutions are document-scoped. A response computed for another Source
      // must never be applied to the working copy that is open now.
      if (resolution.documentId && String(resolution.documentId) !== String(this.documentId)) {
        const dropped = this.journal.rejectInteraction(target.entry.id);
        this._emit("interaction.rejected", { intent: dropped, reason: "resolution_document_mismatch" });
        this._settleIntentWaiter(dropped?.requestId, { ok: false, reason: "resolution_document_mismatch" });
        return;
      }
      if (Number(resolution.revision) !== revision) {
        const dropped = this.journal.rejectInteraction(target.entry.id);
        this._emit("interaction.rejected", { intent: dropped, reason: "resolution_revision_mismatch" });
        this._settleIntentWaiter(dropped?.requestId, { ok: false, reason: "resolution_revision_mismatch" });
        return;
      }

      const completed = this.journal.completeInteraction(target.entry.id);
      const origin = `intent:${resolution.intentType || payload.type}`;
      // Semantic interactions may mutate Source, but they must not seize
      // CodeMirror focus as a side effect. The browser/CM owns focus policy.
      this.applyMutations(resolution.mutations, { origin });
      this._emit("interaction.applied", { intent: payload, resolution, journal: this.journal.summary() });
      let ack = null;
      if (resolution.commit === "immediate") ack = await this.flush();
      this._settleIntentWaiter(completed?.requestId, { ok: true, resolution, ack });
    } catch (error) {
      // Transport/runtime failure is retryable. Preserve semantic intent, but
      // surface the error so the shell/debugger can explain why it paused.
      this.journal.deferInteraction(target.entry.id);
      retryDeferred = true;
      this._emit("interaction.deferred", { intent: payload, reason: "interaction_transport_error", error });
      this._emit("error", { error });
      this._settleIntentWaiter(target.entry?.requestId, { ok: false, reason: "interaction_transport_error", error });
    } finally {
      this._interactionPromise = null;
      if (!retryDeferred && this.journal.isSourceStable && !this._commitBlocked) {
        queueMicrotask(() => void this._drainInteractionQueue());
      }
    }
  }

  _settleIntentWaiter(requestId, result) {
    const key = String(requestId || "");
    if (!key) return false;
    const resolve = this._intentWaiters.get(key);
    if (!resolve) return false;
    this._intentWaiters.delete(key);
    resolve(result);
    return true;
  }

  /**
   * Settle every outstanding intent awaiter. Used when the runtime can no longer
   * answer them (document switch, blocked commit) so a caller such as a TempView
   * apply can never wait forever on a promise that will not settle.
   */
  _settleAllIntentWaiters(result) {
    if (!this._intentWaiters.size) return 0;
    const waiters = [...this._intentWaiters.values()];
    this._intentWaiters.clear();
    for (const resolve of waiters) resolve(result);
    console.warn("[Weavien intent waiters settled]", {
      reason: String(result?.reason || ""),
      count: waiters.length,
    });
    return waiters.length;
  }

  _emit(type, detail) {
    this.dispatchEvent(new CustomEvent(type, { detail }));
  }
}

/**
 * Workbench built-in default editor provider.
 *
 * This is the concrete Markdown adapter, not a second PluginRuntime or editor
 * registry.  The Workbench receives the existing editor client interface;
 * CodeMirror internals, Source transactions and viewport remain private.
 * Other resource views will have their own providers when the public
 * view-contribution contract is introduced.  Markdown remains default.
 */
export const markdownEditorProvider = Object.freeze({
  id: "weavien.editor.markdown",
  default: true,
  documentTypes: Object.freeze(["text/markdown", "text/x-markdown"]),
  create({ parent, protocol, registry, runtime = null, tempViewManager = null, commitDelay = 120 }) {
    const renderBackend = new CodeMirrorRenderBackend(registry);
    return new WeavienEditorClient({
      parent, protocol, renderBackend, runtime, tempViewManager, commitDelay,
    });
  },
});

/** Public Editor Interface composition point — stable startup API. */
export function createEditorRuntime(options) {
  return markdownEditorProvider.create(options);
}

