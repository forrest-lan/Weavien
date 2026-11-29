import { setupDailyWorkbench } from "../daily/daily_workbench.js";

export const DAILY_PLUGIN_ID = "weavien.daily-workbench";
export const DAILY_PANEL_ID = "daily.workbench";

/**
 * Trusted Shell adapter for the built-in Daily controller.
 *
 * PluginRuntime remains the lifecycle authority.  This adapter only maps one
 * known, declarative panel contribution to an already bundled implementation;
 * it is not a second plugin registry or an arbitrary JS loader.
 */
export function createDailyWorkbenchPlugin({
  root,
  launchButton,
  setup = setupDailyWorkbench,
  ...controllerOptions
} = {}) {
  let controller = null;
  let disposed = false;

  function isAvailable(panels = []) {
    return panels.some(item => item?.id === DAILY_PANEL_ID
      && item?.owner === DAILY_PLUGIN_ID
      && item?.descriptor?.surface === "workbench"
      && item?.descriptor?.module === DAILY_PANEL_ID);
  }

  function deactivate() {
    controller?.dispose?.();
    controller = null;
    if (root) root.hidden = true;
  }

  function sync(panels = []) {
    if (disposed) return false;
    const enabled = isAvailable(panels);
    if (launchButton) launchButton.hidden = !enabled;
    if (!enabled) {
      deactivate();
      return false;
    }
    if (!controller) {
      controller = setup({ root, ...controllerOptions });
      if (!controller) {
        if (launchButton) launchButton.hidden = true;
        return false;
      }
    }
    return true;
  }

  function dismiss() {
    if (controller?.dismiss) controller.dismiss();
    else if (root) root.hidden = true;
  }

  function open() {
    if (!controller?.open) return false;
    void controller.open();
    return true;
  }

  function dispose() {
    if (disposed) return;
    disposed = true;
    deactivate();
    if (launchButton) launchButton.hidden = true;
  }

  return Object.freeze({ sync, dismiss, open, dispose,
    isActive: () => Boolean(controller),
    isDisposed: () => disposed });
}
