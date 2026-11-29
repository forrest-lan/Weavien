/** Cross-window requests use the same document flow as File > Open. */
export function installDailyEditorRequests({runtime, openDocument, setStatus}) {
  for (const [eventName, label] of [['daily:planEditRequested','每日安排'],['daily:templateEditRequested','模板']]) {
    runtime.addEventListener(eventName, event => {
      void (async()=>{
        const {path,requestId} = event.detail || {};
        let ok=false, error='';
        try {
          if (!path) throw new Error('文件路径不可用');
          ok = await openDocument(path) === true;
          if (!ok) error='打开未完成，请先处理当前临时编辑或文件操作后重试。';
        } catch (reason) { error=reason.message || String(reason); }
        setStatus(ok ? `已在主编辑器打开${label}` : `打开${label}失败：${error}`);
        if (requestId) await runtime.call('daily_template_editor_complete', requestId, ok, error);
      })().catch(error=>setStatus(`模板打开结果同步失败：${error.message || error}`));
    });
  }
}
