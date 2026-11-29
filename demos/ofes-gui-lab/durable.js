const $ = (selector) => document.querySelector(selector);
const runButton = $("#run");
function setState(text){ $("#state").textContent = text; }
function render(data){
  $("#total").textContent = data.total ?? "—";
  $("#passed").textContent = data.passed ?? "—";
  $("#failed").textContent = data.failed ?? "—";
  $("#elapsed").textContent = data.elapsed_ms == null ? "—" : `${(data.elapsed_ms/1000).toFixed(2)}s`;
  $("#run-id").textContent = new Date().toLocaleString();
  const host = $("#results"); host.replaceChildren();
  for(const item of (data.results || [])){
    const row=document.createElement("article"); row.className=`result ${item.status==="failed"?"failed":""}`;
    const icon=document.createElement("div"); icon.className="result-icon"; icon.textContent=item.status==="passed"?"✓":"!";
    const body=document.createElement("div"); const title=document.createElement("h3"); title.textContent=item.name;
    const detail=document.createElement("p"); detail.textContent=item.detail; body.append(title,detail);
    const time=document.createElement("span"); time.className="time"; time.textContent=`${item.elapsed_ms} ms`;
    row.append(icon,body,time); host.append(row);
  }
  if(!data.results?.length){ host.textContent=data.error || "没有返回测试结果"; }
  setState(data.ok ? "全部实验通过" : `${data.failed ?? "部分"} 项需要检查`);
}
runButton.addEventListener("click", async()=>{
  if(!globalThis.pywebview?.api?.ofes_durable_lab_run){
    setState("Python 桌面宿主未连接");
    $("#results").innerHTML='<div class="empty"><strong>无法连接 Python OFES</strong><p>请从项目根目录运行 python app.py --ofes-lab，不要直接双击 HTML。</p></div>';
    return;
  }
  runButton.disabled=true; runButton.textContent="正在运行实验…"; setState("Python 正在执行隔离测试");
  $("#results").innerHTML='<div class="empty"><strong>实验运行中</strong><p>正在执行 SQLite、HMAC 和独立进程测试，请稍候。</p></div>';
  try{
    const result=await globalThis.pywebview.api.ofes_durable_lab_run();
    render(result);
  }catch(error){
    setState("运行失败");
    $("#results").textContent=`实验调用失败：${error?.message || error}`;
  }finally{
    runButton.disabled=false; runButton.innerHTML='重新运行全部实验 <span>→</span>';
  }
});
window.addEventListener("pywebviewready",()=>setState("Python 宿主已连接"));
