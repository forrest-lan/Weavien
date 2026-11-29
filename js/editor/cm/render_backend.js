import { Decoration, EditorView, StateEffect, StateField, WidgetType } from "../../../public/codemirror/codemirror.bundle.js";

const setPresentationEffect = StateEffect.define();
const revealSourceEffect = StateEffect.define();
const clearRevealEffect = StateEffect.define();
const setTempViewEffect = StateEffect.define();
const clearTempViewEffect = StateEffect.define();

import { normalizeRange, mapRange } from "./range_utils.js";

// TempView owns a non-empty Source anchor in the current CM UTF-16 document.
// Reject invalid anchors rather than clipping them into another Source span.
function validTempRange(range, doc) {
  if (!range || !Number.isInteger(range.from) || !Number.isInteger(range.to)
      || range.from < 0 || range.from >= range.to || range.to > doc.length) return false;
  const splitsSurrogate = position => {
    if (position <= 0 || position >= doc.length) return false;
    const pair = doc.sliceString(position - 1, position + 1);
    return pair.charCodeAt(0) >= 0xd800 && pair.charCodeAt(0) <= 0xdbff
      && pair.charCodeAt(1) >= 0xdc00 && pair.charCodeAt(1) <= 0xdfff;
  };
  return !splitsSurrogate(range.from) && !splitsSurrogate(range.to);
}

function mapTempEntry(value, transaction) {
  if (!value || !validTempRange(value.range, transaction.startState.doc)) return null;
  let removed = false;
  transaction.changes.iterChangedRanges((from, to) => {
    // A whole-anchor deletion/replacement ends the session, even when pasted
    // replacement text has a non-zero length. Undo restores Source, not a UI session.
    if (from < to && from <= value.range.from && to >= value.range.to) removed = true;
  });
  if (removed) return null;
  const range = mapRange(value.range, transaction.changes, -1, 1);
  return validTempRange(range, transaction.newDoc) ? { ...value, range } : null;
}

function rangesOverlap(left, right) {
  if (!left || !right) return false;
  if (left.from === left.to) return right.from <= left.from && left.from <= right.to;
  if (right.from === right.to) return left.from <= right.from && right.from <= left.to;
  return left.from < right.to && right.from < left.to;
}

function selectionInsideRange(selection, range) {
  if (!selection || !range) return false;
  return selection.from >= range.from && selection.to <= range.to;
}

function selectionTouchesRange(selection, range) {
  if (!selection || !range) return false;
  const from = Number(selection.from);
  const to = Number(selection.to);
  if (!Number.isInteger(from) || !Number.isInteger(to)) return false;
  if (from === to) return range.from <= from && from <= range.to;
  return from < range.to && to > range.from;
}

// Renderer-specific source labels may reveal on a narrower subrange than the
// owning Structure node. Cache keys must track this separately from owner
// activation, or moving the caret within the same list row leaves stale widgets.
function numberSourceActive(parts, selection) {
  return parts.some(part => part.role === "list-number"
    && part.visibility === "on-interaction"
    && selectionTouchesRange(selection, part.range));
}

class TempViewWidget extends WidgetType {
  constructor(entry) {
    super();
    this.entry = entry;
  }

  eq(other) {
    return other instanceof TempViewWidget
      && other.entry?.dom === this.entry?.dom
      && other.entry?.itemId === this.entry?.itemId;
  }

  toDOM() { return this.entry.dom; }
  ignoreEvent() { return true; }
}

// Generic derived inline label; CodeMirror retains Source/selection ownership.
class SourceLabelWidget extends WidgetType {
  constructor(text) { super(); this.text = text; }
  eq(other) { return other instanceof SourceLabelWidget && other.text === this.text; }
  toDOM() {
    const label = document.createElement("span");
    label.className = "wv-source-label";
    label.textContent = this.text;
    label.setAttribute("aria-hidden", "true");
    return label;
  }
  ignoreEvent() { return false; }
}

class PresentationWidget extends WidgetType {
  constructor(item, registry, onIntent) {
    super();
    this.item = item;
    this.registry = registry;
    this.onIntent = onIntent;
  }

  eq(other) {
    return other instanceof PresentationWidget
      && other.item.id === this.item.id
      && other.item.renderer === this.item.renderer
      && other.item.source?.from === this.item.source?.from
      && other.item.source?.to === this.item.source?.to
      && JSON.stringify(other.item.data ?? {}) === JSON.stringify(this.item.data ?? {})
      && JSON.stringify(other.item.behavior ?? {}) === JSON.stringify(this.item.behavior ?? {});
  }

  toDOM() {
    const host = document.createElement(this.registry.placement(this.item.renderer) === "block" ? "div" : "span");
    const behavior = this.item?.behavior ?? {};
    host.className = [
      "weavien-presentation",
      `weavien-${this.item.kind}`,
      behavior.intent ? "is-interactive" : "",
    ].filter(Boolean).join(" ");
    host.dataset.presentationId = this.item.id;
    host.appendChild(this.registry.create(this.item.renderer, this.item.data, { item: this.item }));

    if (behavior.intent) {
      host.addEventListener("click", () => {
        this.onIntent?.({
          type: String(behavior.intent),
          scope: String(behavior.intentScope || "document"),
          itemId: this.item.id,
          renderer: this.item.renderer,
          source: { ...(this.item.source ?? {}) },
          data: { ...(this.item.data ?? {}) },
        });
      });
    }
    return host;
  }

  // Interactive presentation controls own their DOM events. Ordinary source
  // editing remains entirely inside CodeMirror.
  ignoreEvent() { return Boolean(this.item?.behavior?.intent); }
}

function sourceMarkSpec(item, registry) {
  const spec = registry.decorate(item.renderer, item.data, { item });
  const classes = [
    "weavien-structure",
    `weavien-${item.kind}`,
    spec.className,
  ].filter(Boolean).join(" ");
  return {
    class: classes,
    attributes: spec.attributes ?? {},
    presentationId: item.id,
  };
}

function decorateSource(item, registry, projection = null) {
  return Decoration.mark(projection?.spec ?? sourceMarkSpec(item, registry));
}

/**
 * Renderer-declared source ranges become two kinds of decoration, and the
 * backend stays generic about both:
 *
 * - a decorative part (`visibility: "always"`) is a colored *mark* whose class
 *   is derived from the renderer's own role name, so a renderer can colour
 *   arbitrary source spans (live code tokens) without the backend knowing any
 *   syntax; and
 * - an `on-interaction` part keeps its existing behaviour: it is replaced
 *   (hidden) while the owning source is not being edited.
 */
function sourcePartDecorations(item, registry, selection, documentLength, projection = null) {
  const owner = normalizeRange(item?.source);
  if (!owner) return [];
  if (projection?.partsError) throw projection.partsError;
  const active = projection ? projection.active : selectionTouchesRange(selection, owner);
  const ranges = [];
  for (const part of projection?.parts ?? registry.sourceParts(item.renderer, item.data, { item })) {
    const range = projection ? part.range : normalizeRange(part?.range);
    if (!projection && (!range || range.from < owner.from || range.to > owner.to || range.to > documentLength || range.from === range.to)) continue;
    const role = projection ? part.role : String(part.role || "source");
    if (part.visibility !== "on-interaction") {
      ranges.push(Decoration.mark({
        class: `wv-${role}`,
        presentationId: item.id,
        presentationPart: role,
      }).range(range.from, range.to));
      continue;
    }
    // A derived ordered number stays readable while editing its content.
    // Reveal the exact typed Source only when selecting the number itself.
    if (role === "list-number" ? selectionTouchesRange(selection, range) : active) continue;
    const options = {
      inclusive: false,
      presentationId: item.id,
      presentationPart: role,
      presentationVisibility: "on-interaction",
    };
    if (typeof part.replacementText === "string") {
      options.widget = new SourceLabelWidget(part.replacementText);
    }
    ranges.push(Decoration.replace(options).range(range.from, range.to));
  }
  return ranges;
}

function replaceSource(item, registry, onIntent) {
  return Decoration.replace({
    widget: new PresentationWidget(item, registry, onIntent),
    block: registry.placement(item.renderer) === "block",
    inclusive: false,
    presentationId: item.id,
    presentationMode: "replace",
  });
}

// Snapshot the actual declarations, not selection coordinates or a revision-only
// cache key. Registry callbacks are evaluated again on every candidate update.
// Only ordinary source marks participate; widgets/reveal/TempView use the full
// path. Prepared declarations are consumed by a fallback build exactly once.
function sourceProjection(item, registry, documentLength, selection) {
  const from = Number(item?.source?.from), to = Number(item?.source?.to);
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || from >= to || to > documentLength
      || String(item?.behavior?.mode || "decorate") !== "decorate") return null;
  const spec = sourceMarkSpec(item, registry);
  const parts = [];
  let declarations;
  try {
    declarations = registry.sourceParts(item.renderer, item.data, { item });
    for (const part of declarations) {
      const range = normalizeRange(part?.range);
      if (!range || range.from < from || range.to > to || range.to > documentLength || range.from === range.to) continue;
      parts.push({role: String(part.role || "source"), range,
        visibility: part.visibility === "on-interaction" ? "on-interaction" : "always",
        replacementText: part.replacementText});
    }
  } catch (partsError) { return {spec, partsError}; }
  return {from, to, renderer: item.renderer, spec, attributes: Object.entries(spec.attributes), parts,
    active: parts.some(part => part.visibility === "on-interaction")
      && selectionTouchesRange(selection, {from, to}),
    numberActive: numberSourceActive(parts, selection)};
}

function reusableProjection(record) {
  // Unknown object-valued attributes/identities are conservative fallbacks.
  const scalar = value => value == null || typeof value === "string" || typeof value === "boolean"
    || (typeof value === "number" && Number.isFinite(value));
  return record && !record.partsError && scalar(record.spec.presentationId)
    && record.attributes.every(([_key, value]) => scalar(value));
}

function projectionScalar(value) {
  return value == null || typeof value === "string" || typeof value === "boolean"
    || (typeof value === "number" && Number.isFinite(value));
}

function comparisonMarkSpec(item, registry) {
  const declaration = registry.decorate(item.renderer, item.data, { item });
  const kindClass = `weavien-${item.kind}`;
  const className = declaration.className;
  // Registry class names are strings. Keep the original coercion path for
  // other values supplied by a custom registry, including throwing Symbols.
  const classes = typeof className === "string"
    ? `weavien-structure ${kindClass}${className ? " " + className : ""}`
    : ["weavien-structure", kindClass, className].filter(Boolean).join(" ");
  return {class: classes, attributes: declaration.attributes ?? {}, presentationId: item.id};
}

// Compare freshly evaluated declarations without allocating another normalized
// part/range or projection record for an equal item. Internal part snapshots
// contain only scalars and are read-only. Keep the fresh spec, including its
// attribute object, so a later mismatch can build without calling renderers twice.
// undefined means equal; every other result is the original fallback shape.
function compareSourceDeclaration(left, item, registry, documentLength, selection, specs) {
  const from = Number(item?.source?.from), to = Number(item?.source?.to);
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || from >= to || to > documentLength
      || String(item?.behavior?.mode || "decorate") !== "decorate") return null;
  const spec = comparisonMarkSpec(item, registry);
  let parts = null, count = 0, interactive = false;
  try {
    const declarations = registry.sourceParts(item.renderer, item.data, { item });
    for (const part of declarations) {
      const range = part?.range;
      const partFrom = Number(range?.from), partTo = Number(range?.to);
      if (!Number.isInteger(partFrom) || !Number.isInteger(partTo) || partFrom < 0 || partTo < partFrom
          || partFrom < from || partTo > to || partTo > documentLength || partFrom === partTo) continue;
      const role = String(part.role || "source");
      const visibility = part.visibility === "on-interaction" ? "on-interaction" : "always";
      const previous = left.parts[count];
      if (!parts && (!previous || previous.role !== role || previous.visibility !== visibility
          || previous.range.from !== partFrom || previous.range.to !== partTo
          || previous.replacementText !== part.replacementText)) {
        parts = left.parts.slice(0, count);
      }
      if (parts) parts.push({role, range: {from: partFrom, to: partTo}, visibility,
        replacementText: part.replacementText});
      if (visibility === "on-interaction") interactive = true;
      count++;
    }
  } catch (partsError) { return {spec, partsError}; }
  // Preserve sourceProjection's evaluation order: renderer, all attribute
  // getters, selection coercion, then scalar/content comparison.
  const renderer = item.renderer;
  const attributes = Object.entries(spec.attributes);
  const sameOwner = from === left.from && to === left.to;
  const active = interactive && selectionTouchesRange(selection, sameOwner ? left : {from, to});
  const numberActive = numberSourceActive(parts ?? left.parts.slice(0, count), selection);
  let same = projectionScalar(spec.presentationId)
    && sameOwner && renderer === left.renderer
    && active === left.active && numberActive === left.numberActive
    && spec.class === left.spec.class
    && spec.presentationId === left.spec.presentationId && !parts && count === left.parts.length
    && attributes.length === left.attributes.length;
  for (let index = 0; index < attributes.length; index++) {
    const [key, value] = attributes[index];
    if (!projectionScalar(value) || key !== left.attributes[index]?.[0] || value !== left.attributes[index]?.[1]) same = false;
  }
  if (same) {
    specs.push(spec);
    return undefined;
  }
  return {from, to, renderer, spec, attributes, parts: parts ?? left.parts.slice(0, count), active, numberActive};
}

function buildDecorations(items, registry, onIntent, documentLength, revealedRange = null, tempEntry = null, selection = null, proof = null, prepared = null) {
  const ranges = [];
  let index = -1;
  for (const item of items ?? []) {
    index++;
    const from = Number(item?.source?.from);
    const to = Number(item?.source?.to);
    if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from || to > documentLength) {
      if (proof) proof.reusable = false;
      continue;
    }

    if (tempEntry) {
      const source = { from, to };
      const sameRenderer = String(item?.renderer || "") === String(tempEntry.renderer || "");
      if (sameRenderer && rangesOverlap(source, tempEntry.range)) continue;
    }

    const mode = String(item?.behavior?.mode || "decorate");
    // One broken renderer must not freeze the whole projection: contain its
    // failure to its own item and report it, instead of aborting the update.
    try {
      if (mode === "decorate") {
        if (from === to) { if (proof) proof.reusable = false; continue; }
        const projection = prepared?.[index] ?? (proof?.reusable ? sourceProjection(item, registry, documentLength, selection) : null);
        if (projection?.error) throw projection.error;
        if (proof?.reusable) {
          proof.records.push(projection);
          if (!reusableProjection(projection)) proof.reusable = false;
        }
        ranges.push(decorateSource(item, registry, projection).range(from, to));
        ranges.push(...sourcePartDecorations(item, registry, selection, documentLength, projection));
        continue;
      }
      if (mode === "replace") {
        if (proof) proof.reusable = false;
        const source = { from, to };
        if (revealedRange && rangesOverlap(source, revealedRange)) continue;
        ranges.push(replaceSource(item, registry, onIntent).range(from, to));
      }
      if (proof) proof.reusable = false;
    } catch (error) {
      if (proof) proof.reusable = false;
      console.error("[Weavien presentation] renderer failed for item", {
        renderer: item?.renderer,
        itemId: item?.id,
        error,
      });
    }
  }
  return Decoration.set(ranges, true);
}

export class CodeMirrorRenderBackend {
  constructor(registry, onIntent = null) {
    this.registry = registry;
    this.onIntent = onIntent;
    this.presentationRevision = null;
    this.currentPresentation = null;
    this._projection = null;

    // One stable emitter is deliberately shared by every widget DOM instance.
    // CodeMirror may reuse an equivalent WidgetType across presentation updates;
    // therefore a DOM click handler must never capture the revision that happened
    // to be current when that DOM node was first created. Read the backend's
    // current revision at click time instead.
    this._emitIntent = intent => {
      const revision = this.presentationRevision;
      console.debug("[Weavien intent emit]", {
        revision,
        scope: intent?.scope,
        type: intent?.type,
        itemId: intent?.itemId,
        source: intent?.source,
      });
      return this.onIntent?.({ ...intent, revision });
    };

    this.revealField = StateField.define({
      create: () => null,
      update: (value, transaction) => {
        let next = value
          ? { ...value, range: mapRange(value.range, transaction.changes, -1, 1) }
          : null;
        for (const effect of transaction.effects) {
          if (effect.is(revealSourceEffect)) next = effect.value;
          if (effect.is(clearRevealEffect)) next = null;
        }
        return next;
      },
    });

    this.tempField = StateField.define({
      create: () => null,
      update: (value, transaction) => {
        let next = mapTempEntry(value, transaction);
        for (const effect of transaction.effects) {
          if (effect.is(setTempViewEffect)) next = effect.value;
          if (effect.is(clearTempViewEffect)) next = null;
        }
        return next?.dom && validTempRange(next.range, transaction.newDoc) ? next : null;
      },
      provide: field => EditorView.decorations.from(field, value => {
        if (!value?.dom || !value?.range) return Decoration.none;
        const decoration = Decoration.replace({
          widget: new TempViewWidget(value),
          block: this.registry.placement(value.renderer) === "block",
          inclusive: false,
          tempViewId: value.itemId,
        }).range(value.range.from, value.range.to);
        return Decoration.set([decoration], true);
      }),
    });

    this.field = StateField.define({
      create: () => Decoration.none,
      update: (value, transaction) => {
        // Keep the last confirmed presentation visually stable while the
        // CodeMirror working copy advances. CodeMirror maps ranges through
        // its own transaction; authoritative presentation is replaced only
        // after the DocumentStore ACKs and a matching revision arrives.
        if (transaction.docChanged || transaction.reconfigured || transaction.effects.some(effect =>
          effect.is(setPresentationEffect) || effect.is(revealSourceEffect) || effect.is(clearRevealEffect)
          || effect.is(setTempViewEffect) || effect.is(clearTempViewEffect))) this._projection = null;
        let next = value.map(transaction.changes);
        for (const effect of transaction.effects) {
          if (effect.is(setPresentationEffect)) next = effect.value;
          if (effect.is(revealSourceEffect)) {
            const itemId = String(effect.value?.itemId || "");
            if (itemId) {
              next = next.update({
                filter: (_from, _to, decoration) => decoration.spec?.presentationId !== itemId,
              });
            }
          }
        }
        return next;
      },
      provide: field => EditorView.decorations.from(field),
    });
  }

  setIntentHandler(handler) {
    this.onIntent = typeof handler === "function" ? handler : null;
  }

  extension() { return [this.revealField, this.field, this.tempField]; }

  getTempView(view) {
    const value = view?.state?.field?.(this.tempField, false);
    return value ? { ...value, range: { ...value.range } } : null;
  }

  getRevealedSource(view) {
    const value = view?.state?.field?.(this.revealField, false);
    return value ? { itemId: value.itemId, range: { ...value.range } } : null;
  }

  openTempView(view, intent, dom) {
    const source = normalizeRange(intent?.source);
    if (!view || !dom || !validTempRange(intent?.source, view.state.doc)) {
      return { ok: false, reason: "invalid_temp_view" };
    }
    if (Number(intent?.revision) !== this.presentationRevision) {
      return { ok: false, reason: "presentation_revision_mismatch" };
    }
    const entry = {
      itemId: String(intent?.itemId || ""),
      renderer: String(intent?.renderer || ""),
      kind: String(intent?.kind || "block"),
      range: source,
      dom,
    };
    const revealed = this.getRevealedSource(view);
    const decorations = buildDecorations(
      this.currentPresentation?.items ?? [],
      this.registry,
      this._emitIntent,
      view.state.doc.length,
      revealed?.range ?? null,
      entry,
      view.state.selection.main,
    );
    view.dispatch({
      effects: [
        setPresentationEffect.of(decorations),
        setTempViewEffect.of(entry),
      ],
    });
    return { ok: true, range: source };
  }

  closeTempView(view) {
    const current = this.getTempView(view);
    if (!current) return false;
    const revealed = this.getRevealedSource(view);
    const decorations = buildDecorations(
      this.currentPresentation?.items ?? [],
      this.registry,
      this._emitIntent,
      view.state.doc.length,
      revealed?.range ?? null,
      null,
      view.state.selection.main,
    );
    view.dispatch({
      effects: [
        clearTempViewEffect.of(true),
        setPresentationEffect.of(decorations),
      ],
    });
    return true;
  }

  handleViewIntent(view, intent, { range } = {}) {
    if (String(intent?.scope || "") !== "view") return { handled: false, ok: false };
    if (String(intent?.type || "") !== "source.reveal") {
      return { handled: true, ok: false, reason: "unknown_view_intent" };
    }
    const source = normalizeRange(range);
    if (!source) return { handled: true, ok: false, reason: "invalid_anchor" };

    // Reveal changes only presentation state. It must not move the caret or
    // steal focus. After source becomes visible, the user's next native
    // CodeMirror click decides selection/cursor placement.
    view.dispatch({
      effects: revealSourceEffect.of({
        itemId: String(intent?.itemId || ""),
        range: source,
      }),
    });
    return { handled: true, ok: true, range: source };
  }

  syncInteractionVisibility(view, selection, presentation) {
    if (!view || !presentation) return false;
    const revealed = this.getRevealedSource(view);
    const keepReveal = Boolean(revealed && selectionInsideRange(selection, revealed.range));
    const temp = this.getTempView(view);
    const candidate = !revealed && !temp ? this._compareProjection(view, selection, presentation) : null;
    if (candidate?.same) return true;
    const proof = {records: [], reusable: !revealed && !temp};
    const decorations = buildDecorations(
      presentation?.items ?? [],
      this.registry,
      this._emitIntent,
      view.state.doc.length,
      keepReveal ? revealed.range : null,
      temp,
      selection,
      proof,
      candidate?.prepared,
    );
    const effects = [setPresentationEffect.of(decorations)];
    if (revealed && !keepReveal) effects.push(clearRevealEffect.of(true));
    view.dispatch({ effects });
    this._rememberProjection(view, presentation, decorations, proof);
    return true;
  }

  _compareProjection(view, selection, presentation) {
    const previous = this._projection;
    if (!previous || previous.doc !== view.state.doc || previous.presentation !== presentation
        || presentation !== this.currentPresentation || previous.revision !== presentation.revision
        || previous.decorations !== view.state.field(this.field, false)
        || previous.records.length !== presentation.items?.length) return null;
    const specs = [];
    for (let index = 0; index < previous.records.length; index++) {
      let next;
      try { next = compareSourceDeclaration(previous.records[index], presentation.items[index], this.registry, view.state.doc.length, selection, specs); }
      catch (error) { next = {error}; }
      if (next !== undefined) {
        const prepared = previous.records.slice(0, index).map((record, offset) => ({...record, spec: specs[offset]}));
        prepared.push(next);
        return {same: false, prepared};
      }
    }
    return {same: true};
  }

  _rememberProjection(view, presentation, decorations, proof) {
    this._projection = presentation && proof.reusable && view.state.field(this.field, false) === decorations
      ? {doc: view.state.doc, presentation, revision: presentation.revision, decorations, records: proof.records}
      : null;
  }

  apply(view, presentation) {
    this.presentationRevision = Number(presentation?.revision);
    this.currentPresentation = presentation ?? null;
    const revealed = this.getRevealedSource(view);
    const selection = view.state.selection.main;
    const keepReveal = Boolean(revealed && selectionInsideRange(selection, revealed.range));
    console.debug("[Weavien presentation apply]", {
      revision: this.presentationRevision,
      itemCount: presentation?.items?.length ?? 0,
      keepReveal,
      revealed,
    });
    const mounted = this.getTempView(view);
    const keepTemp = mounted && (presentation?.items ?? []).some(item =>
      String(item?.renderer || "") === mounted.renderer
      && item?.source?.from === mounted.range.from && item?.source?.to === mounted.range.to);
    const proof = {records: [], reusable: !revealed && !mounted};
    const decorations = buildDecorations(
      presentation?.items ?? [],
      this.registry,
      this._emitIntent,
      view.state.doc.length,
      keepReveal ? revealed.range : null,
      keepTemp ? mounted : null,
      view.state.selection.main,
      proof,
    );
    const effects = [setPresentationEffect.of(decorations)];
    if (mounted && !keepTemp) effects.push(clearTempViewEffect.of(true));
    if (!keepReveal && revealed) effects.push(clearRevealEffect.of(true));
    view.dispatch({ effects });
    this._rememberProjection(view, presentation, decorations, proof);
  }

  clear(view) {
    this.presentationRevision = null;
    this.currentPresentation = null;
    view.dispatch({
      effects: [
        setPresentationEffect.of(Decoration.none),
        clearRevealEffect.of(true),
        clearTempViewEffect.of(true),
      ],
    });
  }
}
