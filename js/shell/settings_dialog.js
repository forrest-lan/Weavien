import { iconMarkup } from "./ui_icons.js";

export function createSettingsDialog({ runtime, editor, setStatus, applyAIPanel = null }) {
  const overlay = document.createElement("div");
  overlay.className = "settings-overlay";
  overlay.hidden = true;
  overlay.innerHTML = `
    <section class="settings-dialog" role="dialog" aria-modal="true" aria-label="设置">
      <header><strong>设置</strong><button type="button" data-action="close" aria-label="关闭">${iconMarkup("close")}</button></header>
      <div class="settings-body">

        <section class="settings-section" aria-label="外观与界面"><h2>外观与界面</h2>
        <label><span>界面风格</span><select data-setting="appearance.visualStyle"><option value="refined">精致 · 推荐</option><option value="minimal">极简 · 轻量</option><option value="classic">经典 · 稳重</option></select></label>
        <label><span>主题</span><select data-setting="appearance.theme"><option value="light">浅色 · 舒适阅读</option><option value="dark">深色 · 沉浸界面</option><option value="system">跟随系统</option></select></label>
        <details class="settings-theme-custom"><summary>程序外观自定义 CSS</summary>
          <input type="file" accept=".css,text/css" data-custom-css="appearance" hidden>
          <button type="button" data-load-css="appearance">加载外观 CSS…</button>
          <button type="button" data-clear-css="appearance">清除</button>
          <small data-css-name="appearance">未加载自定义 CSS</small>
        </details>
        <label><span>界面字体</span><select data-setting="appearance.uiFontPreset"><option value="system">系统默认 · Segoe UI / 微软雅黑</option><option value="yahei">清晰黑体 · 微软雅黑</option><option value="sans">思源黑体 · Noto Sans CJK</option><option value="song">宋体 · 中易宋体</option></select></label>
        <label><span>界面字重</span><select data-setting="appearance.uiFontWeight"><option value="regular">常规</option><option value="medium">中等 · 推荐</option><option value="semibold">加粗</option></select></label>
        <label><span>界面文字对比度</span><select data-setting="appearance.uiTextContrast"><option value="normal">柔和</option><option value="high">清晰 · 推荐</option></select></label>

        </section>
        <section class="settings-section" aria-label="编辑与布局"><h2>编辑与布局</h2>
        <label><span>正文字体</span><select data-setting="editor.fontPreset"><option value="clean">清爽 · 思源黑体</option><option value="writing">书写 · 霞鹜文楷</option><option value="formal">正式 · 思源宋体</option></select></label>
        <label><span>正文字号</span><input type="number" data-setting="editor.fontSize" min="12" max="28" step="1"></label>
        <label class="settings-check"><span>显示行号</span><input type="checkbox" data-setting="editor.lineNumbers"></label>
        <label><span>渲染布局</span><select data-setting="renderLayout.preset"><option value="compact">紧凑</option><option value="standard">标准</option><option value="custom">自定义</option></select></label>
        <div class="settings-render-custom" data-render-custom hidden>
          <label><span>图片最大宽度 (px)</span><input type="number" data-setting="renderLayout.imageMaxWidth" min="160" max="1600" step="20"></label>
          <label><span>图片最大高度 (px)</span><input type="number" data-setting="renderLayout.imageMaxHeight" min="120" max="1200" step="20"></label>
          <label><span>流程图最大高度 (px)</span><input type="number" data-setting="renderLayout.mermaidMaxHeight" min="160" max="1200" step="20"></label>
          <label><span>脑图最大高度 (px)</span><input type="number" data-setting="renderLayout.mindmapMaxHeight" min="160" max="1200" step="20"></label>
          <label><span>块公式上下间距 (em)</span><input type="number" data-setting="renderLayout.mathPadding" min="0" max="0.6" step="0.02"></label>
        </div>
        <label class="settings-check"><span>中文 Markdown 快捷输入</span><input type="checkbox" data-setting="editor.chineseMarkdownInput" title="仅在输入明确的行首标记和空格后转为标准 GFM；不转换粘贴和已有文档"></label>
        </section>
        <section class="settings-section" aria-label="文章阅读"><h2>文章阅读</h2>
        <label><span>文章阅读主题</span><select data-setting="appearance.readingTheme"><option value="classic">经典白纸</option><option value="warm">暖色阅读</option><option value="fresh">清新彩色</option><option value="night">深色阅读</option><option value="custom">自定义 CSS</option></select></label>
        <details class="settings-theme-custom"><summary>文章阅读自定义 CSS</summary>
          <input type="file" accept=".css,text/css" data-custom-css="reading" hidden>
          <button type="button" data-load-css="reading">加载阅读 CSS…</button>
          <button type="button" data-clear-css="reading">清除</button>
          <small data-css-name="reading">未加载自定义 CSS</small>
        </details>

        </section>
      </div>
      <footer><button type="button" data-action="reset">恢复默认</button><button type="button" data-action="done">完成</button></footer>
    </section>`;
  document.body.appendChild(overlay);

  const controls = [...overlay.querySelectorAll("[data-setting]")];
  const theme = createThemeController();
  function applyCustomCss(settings) {
    const appearance = settings?.appearance || {};
    const entries = [
      ["wv-custom-appearance-css", appearance.customCss || ""],
      ["wv-custom-reading-css", appearance.readingCustomCss || ""],
    ];
    for (const [id, css] of entries) {
      let node = document.getElementById(id);
      if (!node) { node = document.createElement("style"); node.id = id; document.head.appendChild(node); }
      const source = typeof css === "string" ? css : "";
      // Reading CSS is scoped to the document surface. Appearance CSS is
      // intentionally global because it styles the application chrome.
      node.textContent = id === "wv-custom-reading-css" && source
        ? `@scope (#editor-workspace) {\\n${source}\\n}`
        : source;
    }
    for (const kind of ["appearance", "reading"]) {
      const name = overlay.querySelector(`[data-css-name="${kind}"]`);
      if (name) name.textContent = appearance[kind === "appearance" ? "customCssName" : "readingCustomCssName"] || "未加载自定义 CSS";
    }
  }
  function readCssFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const css = String(reader.result || "");
        // Keep imported themes self-contained: no remote imports, scriptable
        // CSS expressions, legacy behavior hooks, or external URL fetches.
        if (/@import\b|expression\s*\(|javascript\s*:|-moz-binding|behavior\s*:|url\s*\(/i.test(css)) {
          reject(new Error("主题 CSS 不允许导入外部资源或使用危险 CSS 表达式"));
          return;
        }
        resolve(css);
      };
      reader.onerror = () => reject(new Error("读取 CSS 文件失败"));
      reader.readAsText(file, "utf-8");
    });
  }
  for (const kind of ["appearance", "reading"]) {
    const picker = overlay.querySelector(`[data-custom-css="${kind}"]`);
    overlay.querySelector(`[data-load-css="${kind}"]`)?.addEventListener("click", () => picker?.click());
    picker?.addEventListener("change", async () => {
      const file = picker.files?.[0];
      if (!file) return;
      if (file.size > 512 * 1024) { setStatus?.("CSS 文件不能超过 512 KB"); picker.value = ""; return; }
      try {
        const css = await readCssFile(file);
        const key = kind === "appearance" ? "customCss" : "readingCustomCss";
        const nameKey = kind === "appearance" ? "customCssName" : "readingCustomCssName";
        const a = await runtime.call("settings_set", `appearance.${key}`, css);
        const b = await runtime.call("settings_set", `appearance.${nameKey}`, file.name);
        const c = kind === "reading" ? await runtime.call("settings_set", "appearance.readingTheme", "custom") : null;
        if (a?.ok === false || b?.ok === false || c?.ok === false) throw new Error("保存自定义 CSS 失败");
        setStatus?.(`${kind === "appearance" ? "程序外观" : "文章阅读"} CSS 已加载`);
        await load();
      } catch (error) { setStatus?.(error?.message || "加载 CSS 失败"); }
      finally { picker.value = ""; }
    });
    overlay.querySelector(`[data-clear-css="${kind}"]`)?.addEventListener("click", async () => {
      const key = kind === "appearance" ? "customCss" : "readingCustomCss";
      const nameKey = kind === "appearance" ? "customCssName" : "readingCustomCssName";
      await runtime.call("settings_set", `appearance.${key}`, "");
      await runtime.call("settings_set", `appearance.${nameKey}`, "");
      await load();
      setStatus?.("自定义 CSS 已清除");
    });
  }

  // Font choice is user preference, not document Source or CM interaction.
  // Only cm.config owns editor typography. Font stacks use installed fonts.
  const FONT_PRESETS = Object.freeze({
    clean: '"Inter", "Source Han Sans SC", "Noto Sans CJK SC", "Microsoft YaHei UI", sans-serif',
    writing: '"LXGW WenKai", "霞鹜文楷", "Source Han Sans SC", "Microsoft YaHei", sans-serif',
    formal: '"Source Han Serif SC", "Noto Serif CJK SC", "SimSun", serif',
  });

  // Shell typography applies only to product chrome, not the document or CM6.
  const UI_FONT_PRESETS = Object.freeze({
    system: '"Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", sans-serif',
    yahei: '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif',
    sans: '"Source Han Sans SC", "Noto Sans CJK SC", "Microsoft YaHei UI", sans-serif',
    song: '"SimSun", "宋体", "Source Han Serif SC", serif',
  });
  const UI_FONT_WEIGHTS = Object.freeze({ regular: 400, medium: 500, semibold: 600 });
  function applyShellTypography(appearance) {
    const preset = Object.hasOwn(UI_FONT_PRESETS, appearance.uiFontPreset) ? appearance.uiFontPreset : "system";
    const weight = Object.hasOwn(UI_FONT_WEIGHTS, appearance.uiFontWeight) ? appearance.uiFontWeight : "medium";
    document.documentElement.style.setProperty("--wv-ui-font", UI_FONT_PRESETS[preset]);
    document.documentElement.style.setProperty("--wv-ui-font-display", UI_FONT_PRESETS[preset]);
    document.documentElement.style.setProperty("--wv-ui-body-weight", String(UI_FONT_WEIGHTS[weight]));
    document.body.dataset.uiContrast = appearance.uiTextContrast === "normal" ? "normal" : "high";
  }

  // Renderer-only sizing. Never measure, scroll or set selection in CodeMirror.
  const RENDER_PRESETS = Object.freeze({
    compact: { imageMaxWidth: 640, imageMaxHeight: 300, mermaidMaxHeight: 480, mindmapMaxHeight: 300, mathPadding: 0.06 },
    standard: { imageMaxWidth: 820, imageMaxHeight: 420, mermaidMaxHeight: 620, mindmapMaxHeight: 420, mathPadding: 0.18 },
  });
  const RENDER_LIMITS = Object.freeze({
    imageMaxWidth: [160, 1600, "px", "--wv-render-image-max-width"],
    imageMaxHeight: [120, 1200, "px", "--wv-render-image-max-height"],
    mermaidMaxHeight: [160, 1200, "px", "--wv-render-mermaid-max-height"],
    mindmapMaxHeight: [160, 1200, "px", "--wv-render-mindmap-max-height"],
    mathPadding: [0, 0.6, "em", "--wv-render-math-block-padding-y"],
  });
  function applyRenderLayout(settings) {
    const config = settings?.renderLayout || {};
    const preset = config.preset === "standard" || config.preset === "custom" ? config.preset : "compact";
    const values = preset === "custom" ? config : RENDER_PRESETS[preset];
    for (const [key, [min, max, unit, variable]] of Object.entries(RENDER_LIMITS)) {
      const raw = Number(values?.[key]);
      const fallback = RENDER_PRESETS.compact[key];
      const value = Number.isFinite(raw) ? Math.max(min, Math.min(max, raw)) : fallback;
      document.documentElement.style.setProperty(variable, `${value}${unit}`);
    }
    const customGroup = overlay.querySelector("[data-render-custom]");
    if (customGroup) customGroup.hidden = preset !== "custom";
  }

  function applyAppearance(settings) {
    // Legacy appearance.toolbar remains persisted for configuration
    // compatibility; the workspace no longer renders a toolbar.
    const appearance = settings?.appearance || {};
    theme.apply(appearance);
    const visualStyle = ["refined", "minimal", "classic"].includes(appearance.visualStyle)
      ? appearance.visualStyle : "refined";
    document.body.dataset.visualStyle = visualStyle;
    const readingTheme = ["classic", "warm", "fresh", "night", "custom"].includes(appearance.readingTheme) ? appearance.readingTheme : "classic";
    document.body.dataset.readingTheme = readingTheme;
    const editorShell = document.getElementById("editor-shell");
    const editorWorkspace = document.getElementById("editor-workspace");
    if (editorShell) editorShell.dataset.readingTheme = readingTheme;
    if (editorWorkspace) editorWorkspace.dataset.readingTheme = readingTheme;
    applyCustomCss(settings);
    applyShellTypography(appearance);
    const statusbar = document.querySelector("#app-statusbar");
    // The AI dock is shell chrome; the settings dialog only reports the stored
    // preference and lets the composition root own the panel itself.
    applyAIPanel?.(appearance.aiPanel === true);
    if (statusbar) statusbar.hidden = appearance.statusbar === false;
    editor?.setChineseMarkdownInput?.(settings?.editor?.chineseMarkdownInput === true);
    const fontPreset = settings?.editor?.fontPreset || "clean";
    const fontFamily = FONT_PRESETS[fontPreset] || FONT_PRESETS.clean;
    editor?.config?.apply?.({ gutter: { lineNumbers: settings?.editor?.lineNumbers === true },
      typography: { fontFamily },
    });
    // Editor type size is a user preference too; cm.config clamps it (12-28), so
    // a large screen or high-DPI setup is no longer stuck at the fixed default.
    const fontSize = Number(settings?.editor?.fontSize);
    if (Number.isFinite(fontSize) && fontSize > 0) editor?.config?.apply?.({ typography: { fontSize } });
  }

  function populate(settings) {
    for (const control of controls) {
      const path = control.dataset.setting;
      const value = path.split(".").reduce((cur, key) => cur?.[key], settings);
      if (control.type === "checkbox") control.checked = value === true;
      else if (value != null) control.value = String(value);
    }
    applyAppearance(settings);
    applyRenderLayout(settings);
  }

  async function load() {
    const settings = await runtime.call("settings_snapshot");
    if (settings && settings.ok !== false) populate(settings);
  }

  controls.forEach(control => {
    control.addEventListener("change", async () => {
      let value = control.type === "checkbox" ? control.checked : control.value;
      if (control.type === "number") {
        // Empty number inputs coerce to zero in JS. Never persist an invalid
        // value that differs from the CSS-clamped renderer configuration.
        const raw = control.value.trim();
        const parsed = Number(raw);
        const path = control.dataset.setting;
        const renderKey = path.startsWith("renderLayout.") ? path.slice("renderLayout.".length) : "";
        const limits = RENDER_LIMITS[renderKey];
        const lower = limits ? limits[0] : Number(control.min);
        const upper = limits ? limits[1] : Number(control.max);
        if (!raw || !Number.isFinite(parsed) ||
            (Number.isFinite(lower) && parsed < lower) ||
            (Number.isFinite(upper) && parsed > upper)) {
          setStatus?.("数值超出允许范围，设置未修改");
          await load();
          return;
        }
        value = parsed;
      }
      const result = await runtime.call("settings_set", control.dataset.setting, value);
      if (result?.ok === false) { setStatus?.(`设置失败：${result.error}`); return; }
      await load();
    });
  });

  overlay.querySelector('[data-action="close"]').addEventListener("click", () => close());
  overlay.querySelector('[data-action="done"]').addEventListener("click", () => close());
  overlay.querySelector('[data-action="reset"]').addEventListener("click", async () => { await runtime.call("settings_reset"); await load(); });
  overlay.addEventListener("click", event => { if (event.target === overlay) close(); });

  runtime.addEventListener("settings:changed", () => void load());

  async function open() { await load(); overlay.hidden = false; }
  function close() { overlay.hidden = true; }
  void load();
  return Object.freeze({ open, close, load, applyAppearance });
}

/** Shell theme preference controller. Does not access editor internals or Source. */
export const THEME_MODES = Object.freeze(["light", "dark", "system"]);
const ACCENT_PATTERN = /^#[0-9a-fA-F]{6}$/;

export function createThemeController({
  root = document.documentElement,
  body = document.body,
  matchMedia = (typeof window !== "undefined" ? window.matchMedia?.bind(window) : null),
} = {}) {
  const media = typeof matchMedia === "function"
    ? matchMedia("(prefers-color-scheme: dark)") : null;
  let mode = "light";
  let accent = "#4f6f9f";
  const resolve = () => mode === "system" ? (media?.matches ? "dark" : "light") : mode;
  function paint() {
    body.dataset.theme = resolve();
    root.dataset.themePreference = mode;
    root.style.setProperty("--wv-ui-accent", accent);
  }
  function apply(appearance = {}) {
    mode = THEME_MODES.includes(appearance.theme) ? appearance.theme : "light";
    accent = ACCENT_PATTERN.test(String(appearance.accent || ""))
      ? appearance.accent : "#4f6f9f";
    paint();
    return Object.freeze({ preference: mode, resolved: resolve(), accent });
  }
  const listener = () => { if (mode === "system") paint(); };
  if (typeof media?.addEventListener === "function") media.addEventListener("change", listener);
  else if (typeof media?.addListener === "function") media.addListener(listener);
  function dispose() {
    if (typeof media?.removeEventListener === "function") media.removeEventListener("change", listener);
    else if (typeof media?.removeListener === "function") media.removeListener(listener);
  }
  return Object.freeze({ apply, dispose });
}
