import {
  Compartment,
  EditorState,
  EditorView,
  lineNumbers,
} from "../../../public/codemirror/codemirror.bundle.js";
import { normalizePaste } from "../text_formatting.js";

/**
 * Container-fit granularity. A continuous window drag would otherwise
 * reconfigure the editor on every pixel; the resolved geometry is therefore
 * quantized downward, which keeps the fit conservative (rounding down can only
 * make the text surface narrower than the container allows).
 */
const GEOMETRY_QUANTUM = 8;

/**
 * Declarative CodeMirror configuration boundary.
 *
 * Configuration is non-operational: it may reconfigure editor-owned layout,
 * typography, paint, gutters and static behavior, but it must never edit the
 * document, mutate selection, focus, navigate, scroll, or execute semantic
 * presentation intents.
 *
 * The boundary also owns container measurement. Container size is an input to
 * geometry resolution, so the backend observes its own host element and
 * re-resolves when that size changes; no shell layer measures the editor and no
 * stylesheet participates in geometry.
 */
export class CmConfigAPI {
  constructor(initialConfig = DEFAULT_CM_CONFIG) {
    this._config = normalizeCmConfig(initialConfig);
    this._themeCompartment = new Compartment();
    this._lineNumbersCompartment = new Compartment();
    this._lineWrappingCompartment = new Compartment();
    this._pasteNormalizerCompartment = new Compartment();
    this._view = null;
    this._observer = null;
    this._geometryKey = "";
  }

  extension() {
    const resolved = this._resolve();
    return [
      EditorState.phrases.of(SEARCH_PHRASES_ZH_CN),
      createCmInternalBaseTheme(),
      this._themeCompartment.of(createCmConfigTheme(resolved)),
      this._lineNumbersCompartment.of(resolved.gutter.lineNumbers ? lineNumbers() : []),
      this._lineWrappingCompartment.of(resolved.behavior.lineWrapping ? EditorView.lineWrapping : []),
      this._pasteNormalizerCompartment.of(resolved.behavior.normalizePaste ? pasteNormalizerExtension(EditorView) : []),
    ];
  }

  /** Resolve the current declaration against the currently measured container. */
  _resolve() {
    return resolveCmConfig(this._config, { availableWidth: this._measureAvailableWidth() });
  }

  attach(view) {
    this._view = view || null;
    // A newly attached view starts from declared base geometry, so the first
    // resolution for it must never be skipped by the previous view's key.
    this._geometryKey = "";
    this._observeGeometry();
    // Fit once synchronously so the first painted frame already uses the
    // measured container instead of the declared base geometry.
    this._refreshGeometry();
    return this;
  }

  detach(view = null) {
    if (!view || this._view === view) {
      this._view = null;
      this._stopObserving();
    }
  }

  /**
   * Observe the editor host element, whose box is the same container the shell
   * paper is drawn into. Measuring the host box (rather than the scroller's
   * client width) keeps resolved geometry independent of transient scrollbar
   * presence, so the text column does not jitter when a scrollbar appears.
   */
  _observeGeometry() {
    const target = this._view?.dom || null;
    this._stopObserving();
    if (!target || typeof ResizeObserver !== "function") return;
    this._observer = new ResizeObserver(() => { this._refreshGeometry(); });
    this._observer.observe(target);
  }

  _stopObserving() {
    this._observer?.disconnect?.();
    this._observer = null;
  }

  _measureAvailableWidth() {
    const width = Number(this._view?.dom?.clientWidth ?? 0);
    if (!Number.isFinite(width) || width <= 0) return 0;
    return Math.max(GEOMETRY_QUANTUM, Math.floor(width / GEOMETRY_QUANTUM) * GEOMETRY_QUANTUM);
  }

  /**
   * Re-resolve geometry for the current container size. This is the only
   * non-operational reaction to a size change: it reconfigures the theme
   * compartment and lets the backend re-measure. Source, selection, focus,
   * navigation and scroll state are untouched.
   */
  _refreshGeometry() {
    if (!this._view) return false;
    const key = this._geometryKeyFor(this._resolve());
    if (key === this._geometryKey) return false;
    this.apply({});
    return true;
  }

  _geometryKeyFor(resolved) {
    return [
      resolved.effective.contentTextMaxWidth,
      resolved.layout.content.align,
      resolved.typography.fontSize,
      resolved.typography.lineHeight,
      resolved.typography.fontFamily,
      resolved.typography.letterSpacing,
      resolved.gutter.lineNumbers,
      resolved.behavior.lineWrapping,
    ].join("|");
  }

  apply(patch = {}) {
    this._config = mergeCmConfig(this._config, patch);
    const resolved = this._resolve();
    if (this._view) {
      this._view.dispatch({
        effects: [
          this._themeCompartment.reconfigure(createCmConfigTheme(resolved)),
          this._lineNumbersCompartment.reconfigure(resolved.gutter.lineNumbers ? lineNumbers() : []),
          this._lineWrappingCompartment.reconfigure(resolved.behavior.lineWrapping ? EditorView.lineWrapping : []),
          this._pasteNormalizerCompartment.reconfigure(
            resolved.behavior.normalizePaste ? pasteNormalizerExtension(EditorView) : [],
          ),
        ],
      });
      this._view.requestMeasure();
    }
    this._geometryKey = this._geometryKeyFor(resolved);
    return this.get();
  }

  get() {
    const resolved = this._resolve();
    return {
      layout: {
        container: { ...resolved.layout.container },
        content: { ...resolved.layout.content },
      },
      typography: { ...resolved.typography },
      paint: { ...resolved.paint },
      gutter: { ...resolved.gutter },
      behavior: { ...resolved.behavior },
      effective: { ...resolved.effective },
    };
  }

  capabilities() {
    return {
      layout: {
        container: ["maxWidth", "sideGap", "topGap", "bottomGap", "responsive"],
        content: ["preferredWidth", "maxWidth", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "align", "minSideInset", "responsiveInsetRatio"],
      },
      typography: ["fontSize", "lineHeight", "fontFamily", "letterSpacing"],
      paint: ["textColor", "background", "caretColor", "selectionBackground", "activeLineBackground"],
      gutter: ["lineNumbers"],
      behavior: ["lineWrapping", "normalizePaste"],
      geometryResolution: "container+content",
      declarativeOnly: true,
      preservesSelection: true,
      preservesDocument: true,
      ownsMeasurement: true,
      remembersContainerFit: true,
    };
  }
}

/**
 * The only CodeMirror-internal CSS/theme layer in Weavien.
 *
 * Backend DOM selectors stay private here. Application/Shell CSS never targets
 * `.cm-*`; all geometry/typography/paint values arrive through cm.config.
 */
export function createCmInternalBaseTheme() {
  return EditorView.baseTheme({
    "&": {
      height: "100%",
    },
    ".cm-scroller": {
      overflow: "auto",
    },
    "&.cm-focused": {
      outline: "none",
    },
  });
}

function contentMargin(align) {
  if (align === "left") return "0 auto 0 0";
  if (align === "right") return "0 0 0 auto";
  return "0 auto";
}

export function createCmConfigTheme(resolved) {
  const content = resolved.layout.content;
  const typography = resolved.typography;
  const paint = resolved.paint;

  const root = {
    fontSize: `${typography.fontSize}px`,
    backgroundColor: paint.background,
  };
  if (paint.textColor) root.color = paint.textColor;

  // Horizontal content insets participate in geometry resolution instead of
  // becoming `.cm-content` padding. CodeMirror drawSelection() uses the
  // contentDOM rectangle as the open edge for cross-line selection paint;
  // making that rectangle equal to the resolved text surface keeps selection
  // paint inside the authoring column without touching selection semantics.
  //
  // The content element is a flex child of the scroller. It must be allowed to
  // shrink, and to shrink below its min-content width, so that the resolved
  // geometry — not leftover flex or gutter space — decides the line box width.
  // Without this, a narrow container or an enabled gutter makes the content
  // box wider than the container and text leaves the resolved surface.
  const contentStyle = {
    boxSizing: "border-box",
    width: "100%",
    minWidth: "0",
    flexShrink: "1",
    maxWidth: `${resolved.effective.contentTextMaxWidth}px`,
    margin: contentMargin(content.align),
    padding: `${content.paddingTop}px 0 ${content.paddingBottom}px`,
    lineHeight: String(typography.lineHeight),
    letterSpacing: `${typography.letterSpacing}px`,
  };
  if (typography.fontFamily) contentStyle.fontFamily = typography.fontFamily;

  const spec = {
    "&": root,
    ".cm-content": contentStyle,
    ".cm-activeLine": {
      backgroundColor: paint.activeLineBackground,
    },
  };

  if (paint.caretColor) {
    spec[".cm-cursor, .cm-dropCursor"] = {
      borderLeftColor: paint.caretColor,
    };
  }

  if (paint.selectionBackground) {
    spec["&.cm-focused .cm-selectionBackground, ::selection"] = {
      backgroundColor: paint.selectionBackground,
    };
  }

  return EditorView.theme(spec);
}


/**
 * CodeMirror extension that canonicalizes pasted formatting.
 *
 * It is a *paste* concern only: nothing here runs on typing, on document load or
 * on an internal edit. It is also transparent — when the clipboard content is
 * already canonical the event is not consumed, so the browser's native paste
 * (including its undo grouping) stays in charge.
 */
export function pasteNormalizerExtension(EditorView) {
  return EditorView.domEventHandlers({
    paste(event, view) {
      const clipboard = event.clipboardData;
      if (!clipboard) return false;
      let html = "";
      let text = "";
      try {
        html = clipboard.getData("text/html") || "";
        text = clipboard.getData("text/plain") || "";
      } catch {
        return false;
      }
      if (!html && !text) return false;
      const result = normalizePaste({ html, text, convertRichText: true });
      if (!result.changed || !result.text) return false;
      event.preventDefault();
      view.dispatch(view.state.replaceSelection(result.text));
      return true;
    },
  });
}


/** Native CodeMirror search localization, configured through cm.config. */
export const SEARCH_PHRASES_ZH_CN = Object.freeze({
  Find: "查找",
  Replace: "替换",
  next: "下一个",
  previous: "上一个",
  all: "选择全部匹配项",
  "match case": "区分大小写",
  regexp: "正则表达式",
  "by word": "全字匹配",
  replace: "替换",
  "replace all": "全部替换",
  close: "关闭",
  "current match": "当前匹配项",
  "on line": "所在行",
  "replaced match on line $": "已替换第 $ 行的匹配项",
  "replaced $ matches": "已替换 $ 个匹配项",
  "Go to line": "跳转到行",
  go: "跳转",
});

/**
 * CodeMirror configuration contract tokens.
 *
 * Non-operational CM state is declared here. Container bounds and content
 * preference resolve to effective editor geometry; gutter and behavior are
 * configuration, never imperative interaction commands.
 */

export const DEFAULT_CM_CONFIG = Object.freeze({
  layout: Object.freeze({
    container: Object.freeze({
      maxWidth: 1020,
      sideGap: 48,
      topGap: 0,
      bottomGap: 0,
      // Responsive fit: the backend clamps effective geometry into the
      // container width it measures itself. Disable only for a deliberately
      // fixed geometry (for example offscreen measurement or export).
      responsive: true,
    }),
    content: Object.freeze({
      preferredWidth: 940,
      maxWidth: 940,
      paddingTop: 72,
      paddingRight: 140,
      paddingBottom: 160,
      paddingLeft: 140,
      align: "center",
      // Minimum visual inset between the container (paper) edge and the text
      // surface once the container becomes narrower than the declared bounds.
      minSideInset: 32,
      // Desired share of the paper on each side when the viewport shrinks.
      responsiveInsetRatio: 0.14,
    }),
  }),
  typography: Object.freeze({
    fontSize: 16,
    // Conversation-comfort reading rhythm: airier than a code editor, calmer
    // than a dense document view, and tuned for mixed Chinese/Latin text.
    lineHeight: 1.98,
    fontFamily: null,
    letterSpacing: 0.004,
  }),
  paint: Object.freeze({
    textColor: null,
    background: "transparent",
    caretColor: null,
    selectionBackground: "rgba(64, 136, 211, .30)",
    activeLineBackground: "rgba(58, 64, 72, .018)",
  }),
  gutter: Object.freeze({
    lineNumbers: false,
  }),
  behavior: Object.freeze({
    lineWrapping: true,
    // Paste canonicalization: rich content from other applications enters the
    // Source as规范 Markdown. It rewrites structure and whitespace only, never
    // the words, and a plain-text paste is left untouched.
    normalizePaste: false,
  }),
});

function clampNumber(value, fallback, min, max) {
  const number = Number(value);
  return Number.isFinite(number) ? Math.min(max, Math.max(min, number)) : fallback;
}

function optionalString(value, fallback = null) {
  if (value === null) return null;
  if (value === undefined) return fallback;
  const text = String(value).trim();
  return text || fallback;
}

function normalizeAlign(value, fallback = "center") {
  const next = String(value || fallback);
  return ["left", "center", "right"].includes(next) ? next : fallback;
}

export function normalizeCmConfig(value = {}, fallback = DEFAULT_CM_CONFIG) {
  const base = fallback || DEFAULT_CM_CONFIG;
  const layout = value.layout || {};
  const container = layout.container || {};
  const content = layout.content || {};
  const typography = value.typography || {};
  const paint = value.paint || {};
  const gutter = value.gutter || {};
  const behavior = value.behavior || {};

  return {
    layout: {
      container: {
        maxWidth: clampNumber(container.maxWidth, base.layout.container.maxWidth, 640, 1400),
        sideGap: clampNumber(container.sideGap, base.layout.container.sideGap, 0, 160),
        topGap: clampNumber(container.topGap, base.layout.container.topGap, 0, 160),
        bottomGap: clampNumber(container.bottomGap, base.layout.container.bottomGap, 0, 200),
        responsive: container.responsive === undefined
          ? base.layout.container.responsive !== false
          : container.responsive !== false,
      },
      content: {
        preferredWidth: clampNumber(content.preferredWidth, base.layout.content.preferredWidth, 560, 1200),
        maxWidth: clampNumber(content.maxWidth, base.layout.content.maxWidth, 560, 1200),
        paddingTop: clampNumber(content.paddingTop, base.layout.content.paddingTop, 0, 240),
        paddingRight: clampNumber(content.paddingRight, base.layout.content.paddingRight, 0, 180),
        paddingBottom: clampNumber(content.paddingBottom, base.layout.content.paddingBottom, 24, 320),
        paddingLeft: clampNumber(content.paddingLeft, base.layout.content.paddingLeft, 0, 180),
        align: normalizeAlign(content.align, base.layout.content.align),
        minSideInset: clampNumber(content.minSideInset, base.layout.content.minSideInset, 0, 160),
        responsiveInsetRatio: clampNumber(content.responsiveInsetRatio, base.layout.content.responsiveInsetRatio, 0, 0.4),
      },
    },
    typography: {
      fontSize: clampNumber(typography.fontSize, base.typography.fontSize, 12, 28),
      lineHeight: clampNumber(typography.lineHeight, base.typography.lineHeight, 1.2, 2.4),
      fontFamily: optionalString(typography.fontFamily, base.typography.fontFamily),
      letterSpacing: clampNumber(typography.letterSpacing, base.typography.letterSpacing, -2, 8),
    },
    paint: {
      textColor: optionalString(paint.textColor, base.paint.textColor),
      background: optionalString(paint.background, base.paint.background) || "transparent",
      caretColor: optionalString(paint.caretColor, base.paint.caretColor),
      selectionBackground: optionalString(paint.selectionBackground, base.paint.selectionBackground),
      activeLineBackground: optionalString(paint.activeLineBackground, base.paint.activeLineBackground)
        || "transparent",
    },
    gutter: {
      lineNumbers: gutter.lineNumbers === undefined
        ? Boolean(base.gutter.lineNumbers)
        : gutter.lineNumbers === true,
    },
    behavior: {
      lineWrapping: behavior.lineWrapping === undefined
        ? Boolean(base.behavior.lineWrapping)
        : behavior.lineWrapping !== false,
      normalizePaste: behavior.normalizePaste === undefined
        ? Boolean(base.behavior.normalizePaste)
        : behavior.normalizePaste === true,
    },
  };
}

/**
 * Resolve declared bounds into effective geometry.
 *
 * `availableWidth` is a container width measured by the editor backend itself.
 * When it is positive and `layout.container.responsive` is on, the container-fit
 * rule derives geometry from that measurement instead of trusting declaration
 * alone:
 *
 *   paperWidth          = min(container.maxWidth, availableWidth - 2 * container.sideGap)
 *   contentTextMaxWidth = min(baseTextMaxWidth, paperWidth - 2 * content.minSideInset)
 *
 * The fit is a pure clamp on the declared bounds, so a wide container keeps the
 * authored reading measure exactly, and a narrow container can never let the
 * text surface grow past the container surface. The shell draws its passive
 * paper with the same container rule; it never measures the editor.
 */
export function resolveCmConfig(value, { availableWidth = null } = {}) {
  const config = normalizeCmConfig(value);
  const { container, content } = config.layout;
  const contentMaxWidth = Math.min(container.maxWidth, content.maxWidth, content.preferredWidth);
  const maxVisualInset = Math.min(content.paddingLeft, content.paddingRight);
  const measured = Number(availableWidth);
  const fits = container.responsive && Number.isFinite(measured) && measured > 0;
  const paperWidth = fits
    ? Math.max(0, Math.min(container.maxWidth, measured - (2 * container.sideGap)))
    : container.maxWidth;

  // Responsive reading measure: a bounded, continuous inset rather than a
  // fixed 660px text cap. At full paper width preserve the author's 140px
  // inset; as the paper narrows (AI pane / window zoom), release space faster.
  // The quadratic ratio is a pure geometry function, not a second observer.
  // Only a measured viewport can force a paper narrower than its minimum inset.
  const scale = container.maxWidth > 0 ? Math.min(1, paperWidth / container.maxWidth) : 1;
  const responsiveInset = container.responsive
    ? Math.min(maxVisualInset, Math.max(content.minSideInset, maxVisualInset * scale * scale))
    : maxVisualInset;
  const allowedTextWidth = Math.max(0, paperWidth - 2 * responsiveInset);
  const contentTextMaxWidth = Math.max(0, Math.min(
    contentMaxWidth,
    allowedTextWidth,
    Math.max(0, paperWidth - 2 * Math.min(content.minSideInset, paperWidth / 2)),
  ));
  return {
    ...config,
    effective: {
      contentMaxWidth,
      contentTextMaxWidth,
      containerWidth: fits ? measured : null,
      paperWidth,
      fitsContainer: fits,
    },
  };
}

export function mergeCmConfig(current, patch = {}) {
  const base = normalizeCmConfig(current || DEFAULT_CM_CONFIG);
  const patchLayout = patch.layout || {};
  return normalizeCmConfig({
    layout: {
      container: { ...base.layout.container, ...(patchLayout.container || {}) },
      content: { ...base.layout.content, ...(patchLayout.content || {}) },
    },
    typography: { ...base.typography, ...(patch.typography || {}) },
    paint: { ...base.paint, ...(patch.paint || {}) },
    gutter: { ...base.gutter, ...(patch.gutter || {}) },
    behavior: { ...base.behavior, ...(patch.behavior || {}) },
  }, base);
}
