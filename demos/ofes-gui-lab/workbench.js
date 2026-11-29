import { mountOFESWorkbench } from "../../js/ofes/dynamic_ui_renderer.js";
let api=null, mounted=null, current=null, events=0;
const $=s=>document.querySelector(s);
function log(message){const li=document.createElement("li");li.textContent=`${new Date().toLocaleTimeString()} · ${message}`;$("#events").prepend(li);events++;$("#trace-count").textContent=`${events} 条事件`;}
async function hostApi(){
 if(globalThis.pywebview?.api?.ofes_presentation)return globalThis.pywebview.api;
 await new Promise((resolve,reject)=>{const ready=()=>{if(globalThis.pywebview?.api?.ofes_presentation){clearTimeout(timer);removeEventListener("pywebviewready",ready);resolve();}};const timer=setTimeout(()=>reject(new Error("Python 桌面宿主未连接")),15000);addEventListener("pywebviewready",ready);ready();});
 return globalThis.pywebview.api;
}
function paintSide(p){
 const units=$("#unit-list");units.replaceChildren();
 for(const u of p.units||[]){
  const item=document.createElement("div");item.className="unit-item";
  const state=document.createElement("span");state.className=`unit-state ${u.active?"":"off"}`;
  state.textContent=u.active?"参与组合":(u.status?.availability?.available===false?"资源不可用":"待连接");
  const name=document.createElement("strong");name.textContent=u.title;
  const meta=document.createElement("small");
  const provider=u.status?.provider?.id||u.status?.availability?.provider||"本地能力";
  meta.textContent=`${u.element_id} · ${provider} · ${(u.capabilities||[]).join(" / ")}`;
  item.append(state,name,meta);units.append(item);
 }
 const rels=$("#relation-list");rels.replaceChildren();
 for(const r of (p.relations||[]).filter(x=>x.state!=="dissolved")){
  const card=document.createElement("div");card.className="relation-item";
  const title=document.createElement("strong");title.textContent=`${r.source} → ${r.target}`;
  const fields=(r.field_map||[]).map(x=>`${x.source} → ${x.target}`).join("，");
  const meta=document.createElement("small");meta.textContent=`${r.source_operation} → ${r.target_operation}${fields?` · 数据映射：${fields}`:""}`;
  const permission=document.createElement("small");permission.textContent=`请求权限：${(r.required_permissions||[]).join("、")||"无额外权限"}`;
  const status=document.createElement("div");status.className=`relation-status ${r.state==="active"?"active":""}`;
  status.textContent=r.state==="proposed"?"等待授权":r.state==="active"?"已授权并激活":r.state;
  const actions=document.createElement("div");actions.className="relation-actions";
  const allowed=r.allowed_actions||(r.state==="proposed"?["authorize_relation","release_relation"]:r.state==="active"?["suspend_relation","release_relation"]:[]);
  const labels={authorize_relation:"授权并激活",suspend_relation:"暂停",pause_relation:"暂停",resume_relation:"恢复",release_relation:"解除",dissolve_relation:"解除"};
  for(const action of allowed){const b=document.createElement("button");b.textContent=labels[action]||action;b.addEventListener("click",()=>dispatch(action,{relation_id:r.id,authorized:true}));actions.append(b);}
  card.append(title,meta,permission,status,actions);rels.append(card);
 }
 if(p.error){const detail=p.error.detail?.error||{};log(`组合失败：${p.error.cause||detail.message||p.error.message||"未知原因"}`);}
 const active=(p.relations||[]).filter(x=>x.state==="active").length;
 const proposed=(p.relations||[]).filter(x=>x.state==="proposed").length;
 $("#readiness").textContent=p.can_execute?"能力组合已就绪":proposed?`还有 ${proposed} 条关系待授权`:"等待可用能力";
 $("#readiness").classList.toggle("ready",!!p.can_execute);
 $("#deliverable-state").textContent=p.execution?.status||"尚未执行";
 $("#save").disabled=!hasMarkdown(p);
 paintEvidence(p);
}
function hasMarkdown(p){return Object.values(p.execution?.outputs||{}).some(v=>typeof v?.markdown==="string"||typeof v?.document?.markdown==="string");}
function paintEvidence(p){
 const box=$("#evidence");box.replaceChildren();
 const outputs=p.execution?.outputs||{};
 const analysis=outputs["unit.analysis"]?.analysis;
 const sources=analysis?.sources||p.data_sources||[];
 if(!p.execution){box.className="evidence empty";box.textContent="执行完成后，这里显示来源、事实、推断和待核实问题。";return;}
 box.className="evidence";
 const drafted=outputs["unit.document-writer"]?.document;
 const summary=drafted?.markdown||outputs["unit.summary"]?.markdown||"";
 if(drafted?.drafting){const badge=document.createElement("span");badge.className="pill";badge.textContent=drafted.drafting.ai_assisted?"AI 辅助润色 · 来源标记检查通过":`保留原始摘要 · ${drafted.drafting.fallback_reason||"未启用 AI 润色"}`;box.append(badge);}
 if(summary){const pre=document.createElement("pre");pre.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;margin:0;font:inherit;font-size:12px;line-height:1.65";pre.textContent=summary;box.append(pre);}
 const addList=(title,items)=>{const h=document.createElement("h3");h.textContent=title;box.append(h);const ul=document.createElement("ul");for(const x of (items||[])){const li=document.createElement("li");li.textContent=typeof x==="string"?x:x.statement||JSON.stringify(x);ul.append(li);}if(!items?.length){const li=document.createElement("li");li.textContent="暂无";ul.append(li);}box.append(ul);};
 if(analysis){addList(`可追溯事实（${analysis.facts?.length||0}）`,analysis.facts);addList(`AI 推断（${analysis.inferences?.length||0}）`,analysis.inferences);addList(`待核实问题（${analysis.openQuestions?.length||0}）`,analysis.openQuestions);}
 const sh=document.createElement("h3");sh.textContent=`检索来源（${sources.length}）`;box.append(sh);
 for(const src of sources){const span=document.createElement("span");span.className="pill";span.textContent=`${src.citationId||"来源"} · ${src.title||src.path||"资料"}`;box.append(span);}
}
async function dispatch(action,payload={}){
 const response=await api.ofes_action(action,payload);
 if(!response?.ok)throw new Error(response?.error||"OFES action failed");
 current=response.presentation;
 await render();
 log(action==="authorize_relation"?"用户授权并激活一条关系":action==="execute"?"组合执行完成":`执行操作：${action}`);
 return response;
}
async function rendererDispatch(action,payload={}){
 const response=await api.ofes_action(action,payload);
 if(!response?.ok)throw new Error(response?.error||"OFES action failed");
 current=response.presentation;paintSide(current);
 log(action==="authorize_relation"?"用户授权并激活一条关系":action==="execute"?"组合执行完成":`执行操作：${action}`);
 return response;
}
async function render(){
 const response=await api.ofes_presentation();if(!response?.ok)throw new Error(response?.error||"OFES unavailable");
 current=response.presentation;$("#workbench-root").replaceChildren();
 mounted=mountOFESWorkbench($("#workbench-root"),current,{dispatch:rendererDispatch,onError:e=>log(`错误：${e.message}`)});
 paintSide(current);
}
async function addWriter(){
 try{
  let response=await api.ofes_action("register_document_writer");
  if(!response?.ok)throw new Error(response?.error||"register failed");
  response=await api.ofes_action("suggest_relations",{target_element:"unit.document-writer"});
  if(!response?.ok)throw new Error(response?.error||"relation discovery failed");
  current=response.presentation;await render();log("文档写作单元已注册；新关系仍需逐条授权。");
 }
 catch(e){log(`添加写作单元失败：${e.message}`);}
}
async function saveReport(){
 if(!hasMarkdown(current))return;
 const path=$("#save-path").value.trim();if(!path){alert("请填写保存文件名");return;}
 const inspected=await api.ofes_action("preview_save",{path});
 current=inspected?.presentation||current;
 if(current?.error){log(`保存预检失败：${current.error.message}`);return;}
 const preview=current.save||{};
 if(!confirm(`${preview.exists?"文件已存在，确认覆盖":"确认保存到"}：\n${preview.path||path}\n\n不会修改检索到的原始资料。`))return;
 const response=await api.ofes_action("save_document",{path,confirmed:true,overwrite:preview.exists===true});
 if(response?.presentation){current=response.presentation;paintSide(current);}
 if(current?.error)log(`保存失败：${current.error.message}`);else log(`报告已通过现有文件服务保存：${path}`);
 await render();
}
async function refreshAIStatus(){
 const label=$("#ai-status");
 label.textContent="正在读取 Weavien AIService 状态…";
 try{
  const result=await api.ai_config_snapshot();
  if(!result?.ok)throw new Error(result?.error||"读取 AI 配置失败");
  const config=result.config||{}, status=result.status||{};
  const health=status.health||{};
  const provider=config.provider||status.provider||"unknown";
  const model=provider==="llama.cpp"?(config.model_path||"未选择 GGUF 模型"):(config.api_model||"未指定远程模型");
  const ready=health.ok===true;
  label.textContent=`${provider} · ${model} · ${ready?"可用":"未就绪："+(health.state||"unknown")} · ${status.loaded?"已加载":"按需加载"}`;
  label.dataset.ready=ready?"true":"false";
  return {ready,config,status};
 }catch(error){label.textContent=`无法读取原有 AI 服务：${error.message}`;label.dataset.ready="false";return null;}
}
async function testExistingAI(){
 const button=$("#ai-test"), label=$("#ai-status");
 button.disabled=true;label.textContent="正在通过 Weavien 原有 AIService 发送最小测试请求…";
 try{
  const result=await api.ai_test_connection();
  if(!result?.ok)throw new Error(result?.error||"模型连接测试失败");
  label.textContent=`连接成功 · ${result.reply||"模型已响应"}`;
  label.dataset.ready="true";
  log("原有 AIService 最小连接测试成功。");
  await render();
 }catch(error){
  label.textContent=`模型连接测试失败：${error.message}`;
  label.dataset.ready="false";
  log(`AI 连接测试失败：${error.message}`);
 }finally{button.disabled=false;}
}
async function chooseExistingModel(){
 const button=$("#ai-choose");button.disabled=true;
 try{
  const selected=await api.ai_choose_model();
  if(!selected?.ok)throw new Error(selected?.error||"模型选择失败");
  if(selected.cancelled||!selected.path)return;
  const saved=await api.ai_config_update({provider:"llama.cpp",model_path:selected.path});
  if(!saved?.ok)throw new Error(saved?.error||"模型配置保存失败");
  await refreshAIStatus();await render();
  log("已通过 Weavien 原有 AIService 更新本地模型配置；编辑器 AI 与 OFES 共用同一服务实例。");
 }catch(error){log(`模型配置失败：${error.message}`);alert(`模型配置失败：${error.message}`);}
 finally{button.disabled=false;}
}
async function init(){
 api=await hostApi();
 await refreshAIStatus();
 await render();
 $("#add-writer").addEventListener("click",addWriter);
 $("#refresh").addEventListener("click",()=>render().then(()=>log("运行状态已刷新")).catch(e=>log(e.message)));
 $("#save").addEventListener("click",saveReport);
 $("#ai-refresh").addEventListener("click",async()=>{await refreshAIStatus();await render();});
 $("#ai-test").addEventListener("click",testExistingAI);
 $("#ai-choose").addEventListener("click",chooseExistingModel);
 log("已连接 Python OFES；RAG、AI 分析、编辑器 AI 使用同一组 Weavien 服务实例。");
}
init().catch(e=>{console.error(e);$("#readiness").textContent=`初始化失败：${e.message}`;$("#workbench-root").textContent=e.stack||e.message;});
