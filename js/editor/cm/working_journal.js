import { normalizeRange, mapRange } from "./range_utils.js";

function mixedOrigin(entries) {
  const origins = new Set(entries.map(entry => entry.origin));
  return origins.size === 1 ? entries[0].origin : "mixed";
}

/**
 * CodeMirror Working Journal.
 *
 * This is an operation journal, never a shadow document. CodeMirror owns the
 * only working-copy text. The journal owns only unacknowledged reversible
 * ChangeSets and semantic intents waiting for a confirmed presentation.
 *
 * Operation states:
 *   pending   -> inflight -> ACK/drop
 *       \-> cancelled
 *
 * Interaction states:
 *   queued -> resolving -> completed/drop
 *                     \-> queued (deferred/retry)
 *                     \-> rejected/drop
 */
export class WorkingJournal {
  constructor(revision = 0) {
    this._sequence = 0;
    this.reset(revision);
  }

  reset(revision = 0) {
    this.confirmedRevision = Number(revision) || 0;
    this.pending = [];
    this.inflight = null;

    // Presentation mapping is a projection aid only. It never owns source text.
    this.presentationRevision = null;
    this.presentationChanges = null;
    this.interactions = [];
  }

  get hasPending() { return this.pending.length > 0; }
  get hasInflight() { return Boolean(this.inflight); }
  get hasInteractions() { return this.interactions.length > 0; }
  get hasResolvingInteraction() { return this.interactions.some(entry => entry.state === "resolving"); }
  get canRevert() { return this.pending.length > 0; }
  get isSourceStable() { return !this.hasPending && !this.hasInflight; }

  bindPresentation(revision) {
    this.presentationRevision = Number(revision);
    this.presentationChanges = null;
  }

  isPresentationBound(revision) {
    return Number(revision) === this.presentationRevision;
  }

  /** Record one CM document transaction and its exact inverse. */
  record(changes, startDocument, { origin = "editor" } = {}) {
    if (!changes || changes.empty) return null;

    const entry = {
      id: `op-${++this._sequence}`,
      origin: String(origin || "editor"),
      state: "pending",
      changes,
      inverse: changes.invert(startDocument),
    };
    this.pending.push(entry);
    this._mapWorkingState(changes);
    return entry;
  }

  /** Compose all pending operations into one base-revision commit batch. */
  beginCommit() {
    if (this.inflight || !this.pending.length) return null;

    const entries = this.pending.splice(0);
    let changes = entries[0].changes;
    for (let index = 1; index < entries.length; index += 1) {
      changes = changes.compose(entries[index].changes);
    }

    // Native CM undo may reduce the pending sequence to no net source change.
    if (changes.empty) {
      for (const entry of entries) entry.state = "cancelled";
      return {
        empty: true,
        entries,
        changes,
        baseRevision: this.confirmedRevision,
        origin: mixedOrigin(entries),
      };
    }

    for (const entry of entries) entry.state = "inflight";
    this.inflight = {
      entries,
      changes,
      baseRevision: this.confirmedRevision,
      origin: mixedOrigin(entries),
    };
    return this.inflight;
  }

  acknowledge(revision) {
    this.confirmedRevision = Number(revision);
    this.inflight = null;
  }

  /** Restore a failed inflight batch to the head of pending history. */
  rejectInflight() {
    if (!this.inflight) return [];
    const entries = this.inflight.entries;
    for (const entry of entries) entry.state = "pending";
    this.pending = [...entries, ...this.pending];
    this.inflight = null;
    return entries;
  }

  /** Withdraw only the newest not-yet-sent operation. */
  revertLastPending() {
    const entry = this.pending.pop() ?? null;
    if (!entry) return null;
    entry.state = "cancelled";
    this._mapWorkingState(entry.inverse);
    return entry;
  }

  /** Bind a renderer intent to the current CM working-copy range. */
  bindIntent(intent) {
    if (!this.isPresentationBound(intent?.revision)) return null;
    const anchor = this.currentRangeFromPresentation(intent?.source);
    if (!anchor) return null;
    const entry = {
      id: `intent-${++this._sequence}`,
      type: String(intent?.type || ""),
      state: "queued",
      attempts: 0,
      sourceRevision: Number(intent?.revision),
      sourceItemId: String(intent?.itemId || ""),
      renderer: String(intent?.renderer || ""),
      requestId: String(intent?.requestId || ""),
      data: { ...(intent?.data ?? {}) },
      anchor,
    };
    if (!entry.type) return null;
    this.interactions.push(entry);
    return entry;
  }

  peekIntent() { return this.interactions[0] ?? null; }

  /** Resolve the first queued intent against a freshly confirmed presentation. */
  beginInteraction(presentation) {
    const entry = this.peekIntent();
    if (!entry || entry.state === "resolving") return null;
    const item = (presentation?.items ?? []).find(candidate => {
      const source = normalizeRange(candidate?.source);
      const sameRange = source
        && source.from === entry.anchor.from
        && source.to === entry.anchor.to;
      if (!sameRange) return false;
      if (entry.renderer) return String(candidate?.renderer || "") === entry.renderer;
      return String(candidate?.behavior?.intent || "") === entry.type;
    }) ?? null;
    if (!item) return { entry, item: null };
    entry.state = "resolving";
    entry.attempts += 1;
    return { entry, item };
  }

  deferInteraction(id) {
    const entry = this.interactions.find(candidate => candidate.id === id);
    if (!entry) return null;
    entry.state = "queued";
    return entry;
  }

  completeInteraction(id) {
    return this._removeInteraction(id, "completed");
  }

  rejectInteraction(id) {
    return this._removeInteraction(id, "rejected");
  }

  currentRangeFromPresentation(source) {
    const range = normalizeRange(source);
    if (!range) return null;
    return this.presentationChanges ? mapRange(range, this.presentationChanges) : range;
  }

  summary() {
    return {
      confirmedRevision: this.confirmedRevision,
      presentationRevision: this.presentationRevision,
      pending: this.pending.map(entry => ({ id: entry.id, origin: entry.origin, state: entry.state })),
      inflight: this.inflight
        ? this.inflight.entries.map(entry => ({ id: entry.id, origin: entry.origin, state: entry.state }))
        : [],
      interactions: this.interactions.map(entry => ({
        id: entry.id,
        type: entry.type,
        state: entry.state,
        attempts: entry.attempts,
        renderer: entry.renderer,
        requestId: entry.requestId,
        anchor: { ...entry.anchor },
      })),
    };
  }

  _removeInteraction(id, finalState) {
    const index = this.interactions.findIndex(candidate => candidate.id === id);
    if (index < 0) return null;
    const [entry] = this.interactions.splice(index, 1);
    entry.state = finalState;
    return entry;
  }

  _mapWorkingState(changes) {
    if (this.presentationRevision != null) {
      this.presentationChanges = this.presentationChanges
        ? this.presentationChanges.compose(changes)
        : changes;
    }
    if (this.interactions.length) {
      this.interactions = this.interactions.map(entry => ({
        ...entry,
        anchor: mapRange(entry.anchor, changes),
      }));
    }
  }
}
