import { mountOFESWorkbench } from './dynamic_ui_renderer.js';

/** Main-window OFES surface. Python owns the graph, authorization and execution. */
export function createOFESWorkspace({ root, launchButton, closeButton, content, runtime, onStatus = () => {}, onSurfaceChange = () => {} }) {
  let mounted = null;
  let opened = false;
  let loading = false;

  const setStatus = value => {
    const target = root?.querySelector('#ofes-workspace-status');
    if (target) target.textContent = String(value || '');
  };

  async function refresh() {
    if (loading || !runtime?.available) {
      if (!runtime?.available) setStatus('Python Runtime 不可用');
      return;
    }
    loading = true;
    setStatus('正在同步功能关系…');
    try {
      const response = await runtime.call('ofes_presentation');
      if (!response?.ok || !response.presentation) throw new Error(response?.error || 'ofes_presentation_unavailable');
      render(response.presentation);
      setStatus(`${response.presentation.units?.length || 0} 个功能单元 · ${response.presentation.relations?.length || 0} 条关系`);
    } catch (error) {
      content.replaceChildren();
      const message = document.createElement('p');
      message.className = 'ofes-workspace-error';
      message.textContent = `工作空间加载失败：${error.message || error}`;
      content.append(message);
      setStatus('连接失败');
      onStatus(`OFES 工作空间加载失败：${error.message || error}`);
    } finally { loading = false; }
  }

  function render(presentation) {
    mounted?.destroy();
    content.replaceChildren();
    mounted = mountOFESWorkbench(content, presentation, {
      dispatch: async (action, payload = {}) => {
        const response = await runtime.call('ofes_action', action, payload);
        if (!response?.ok || !response.presentation) throw new Error(response?.error || response?.presentation?.error?.message || 'ofes_action_failed');
        setStatus(`${response.presentation.units?.length || 0} 个功能单元 · ${response.presentation.relations?.length || 0} 条关系`);
        return response.presentation;
      },
      onError: error => {
        setStatus(`操作未完成：${error.message || error}`);
        onStatus(`OFES：${error.message || error}`);
      },
    });
  }

  function open() {
    opened = true;
    root.hidden = false;
    document.body.classList.add('ofes-workspace-open');
    onSurfaceChange(true);
    void refresh();
  }
  function close() {
    opened = false;
    root.hidden = true;
    document.body.classList.remove('ofes-workspace-open');
    onSurfaceChange(false);
  }
  // Switching to a real document returns the content column to the document view.
  // The OFES tab itself remains open in the shared tab strip and can be reactivated.
  const dismissOnDocumentNavigation = event => {
    if (!opened) return;
    const target = event.target;
    const tab = target && typeof target.closest === 'function'
      ? target.closest('.document-tab:not(.workbench-tab), #new-tab-button')
      : null;
    if (tab) close();
  };
  launchButton?.addEventListener('click', open);
  closeButton?.addEventListener('click', close);
  document.addEventListener('keydown', event => { if (opened && event.key === 'Escape') close(); });
  document.addEventListener('click', dismissOnDocumentNavigation, true);
  return {
    open, close, refresh,
    get opened() { return opened; },
    destroy() {
      document.removeEventListener('click', dismissOnDocumentNavigation, true);
      close();
      mounted?.destroy();
      mounted = null;
    },
  };
}