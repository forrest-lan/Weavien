/* Read-only appearance sync for secondary WebViews; no document capabilities. */
(() => {
  let appearance = {};
  const media = typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function paint() {
    const body = document.body;
    if (!body) return;
    body.dataset.theme = appearance.theme === 'dark' || (appearance.theme === 'system' && media.matches) ? 'dark' : 'light';
    body.dataset.visualStyle = ['refined','minimal','classic'].includes(appearance.visualStyle) ? appearance.visualStyle : 'refined';
    body.dataset.uiContrast = appearance.uiTextContrast === 'normal' ? 'normal' : 'high';
    const fonts = {sans:'"Source Han Sans SC", "Noto Sans CJK SC", sans-serif',song:'"SimSun", "宋体", serif',yahei:'"Microsoft YaHei UI", "Microsoft YaHei", sans-serif',system:'"Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif'};
    body.style.setProperty('--wv-ui-font', fonts[appearance.uiFontPreset] || fonts.system);
    body.style.fontWeight = {regular:'400',medium:'500',semibold:'600'}[appearance.uiFontWeight] || '500';
  }
  async function sync() {
    const api = window.pywebview?.api;
    if (!api?.appearance_snapshot) return;
    try { appearance = await api.appearance_snapshot() || {}; paint(); }
    catch (error) { console.warn('[appearance] Cannot refresh window appearance', error); }
  }
  window.addEventListener('pywebviewready', sync);
  window.addEventListener('focus', sync);
  if (typeof media?.addEventListener === 'function') media.addEventListener('change', paint);
  else if (typeof media?.addListener === 'function') media.addListener(paint);
  try { paint(); } catch (error) { console.warn('[appearance] initial paint failed', error); }
  void sync();
})();
