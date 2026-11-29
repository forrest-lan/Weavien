/** Safe DOM renderer for host-validated OFES PresentationManifest view models. */
const INPUTS = new Set(['text','textarea','number','checkbox','select','button']);
const OUTPUTS = new Set(['text','markdown','source-list','table','status','json']);
const make = (doc, tag, cls, text) => { const n=doc.createElement(tag); if(cls)n.className=cls; if(text!==undefined)n.textContent=String(text); return n; };
function validate(spec){
 if(!spec||spec.kind!=='element'||!spec.element_id||!spec.operation_id) throw new TypeError('invalid_dynamic_ui_spec');
 for(const x of spec.inputs||[]) if(!INPUTS.has(x.type)) throw new TypeError(`unsupported_input:${x.type}`);
 for(const x of spec.outputs||[]) if(!OUTPUTS.has(x.type)) throw new TypeError(`unsupported_output:${x.type}`);
}
function format(value,view){ if(value==null)return ''; if(['json','table','source-list'].includes(view)||typeof value==='object')return JSON.stringify(value,null,2); return String(value); }
export function mountElement(container,spec,{invoke,onError=()=>{}}={}){
 if(!container?.ownerDocument)throw new TypeError('dom_container_required'); if(typeof invoke!=='function')throw new TypeError('invoke_callback_required'); validate(spec);
 const d=container.ownerDocument,root=make(d,'section',`ofes-element ofes-layout-${spec.layout||'panel'}`); root.dataset.elementId=spec.element_id;
 root.append(make(d,'h2','ofes-title',spec.title||spec.element_id)); if(spec.description)root.append(make(d,'p','ofes-description',spec.description));
 if(spec.status){const availability=spec.status.availability||{};root.append(make(d,'div',`ofes-status is-${availability.state||spec.status.lifecycle||'unknown'}`,`${availability.available===false?'不可用':'可用'} · ${availability.state||spec.status.lifecycle||'unknown'}${availability.reason?` · ${availability.reason}`:''}`));}
 const form=make(d,'form','ofes-form'),controls=new Map();
 for(const f of spec.inputs||[]){const group=make(d,'label','ofes-field');group.append(make(d,'span','ofes-field-label',f.label));let c;
  if(f.type==='textarea')c=make(d,'textarea','ofes-control');
  else if(f.type==='select'){c=make(d,'select','ofes-control');for(const v of f.options||[]){const o=make(d,'option','',v);o.value=v;c.append(o);}}
  else if(f.type==='button'){c=make(d,'button','ofes-control',f.label);c.type='submit';}
  else{c=make(d,'input','ofes-control');c.type=f.type==='checkbox'?'checkbox':f.type;}
  c.name=f.id;if(f.placeholder)c.placeholder=f.placeholder;if(f.required)c.required=true;if(f.type!=='button')group.append(c);form.append(group);controls.set(f.id,{control:c,spec:f});
 }
 const submit=make(d,'button','ofes-submit','执行');submit.type='submit';form.append(submit);const outputs=make(d,'div','ofes-outputs');
 for(const o of spec.outputs||[]){const section=make(d,'section','ofes-output');section.dataset.outputId=o.id;section.append(make(d,'h3','',o.label),make(d,'div','ofes-output-value',format(spec.values?.[o.id],o.type)));outputs.append(section);}
 const ready=()=>spec.active!==false&&spec.enabled!==false&&[...controls.values()].every(({control:c,spec:f})=>!f.required||f.type==='checkbox'||String(c.value||'').trim());
 const updateReady=()=>{submit.disabled=!ready();};
 for(const {control} of controls.values()){control.addEventListener('input',updateReady);control.addEventListener('change',updateReady);} updateReady();
 form.addEventListener('submit',async ev=>{ev.preventDefault();if(!ready())return;submit.disabled=true;try{const payload={};for(const [id,e] of controls){const f=e.spec,c=e.control;if(f.type==='button')continue;payload[id]=f.type==='checkbox'?!!c.checked:f.type==='number'?Number(c.value):c.value;if(f.type==='number'&&!Number.isFinite(payload[id]))throw new TypeError(`invalid_number:${id}`);}const result=await invoke(spec.operation_id,payload);for(const o of spec.outputs||[]){const target=outputs.querySelector(`[data-output-id="${o.id}"] .ofes-output-value`);if(target)target.textContent=format(result?.[o.id],o.type);}}catch(err){onError(err);}finally{updateReady();}});
 root.append(form,outputs);container.append(root);return{element:root,controls,destroy(){root.remove();}};
}
export function mountWorkspace(container,workspace,elementSpecs,options={}){if(workspace?.kind!=='workspace'||!Array.isArray(workspace.children))throw new TypeError('invalid_workspace_spec');const byId=new Map(elementSpecs.map(x=>[x.element_id,x])),mounted=[];for(const child of workspace.children){const spec=byId.get(child.element_id);if(spec)mounted.push(mountElement(container,spec,options));}return{mounted,destroy(){mounted.forEach(x=>x.destroy());}};}

/** Render the Python-owned runtime contract and delegate every action back to it. */
export function mountOFESWorkbench(container,presentation,{dispatch,onError=()=>{}}={}){
 if(!container?.ownerDocument)throw new TypeError('dom_container_required');if(typeof dispatch!=='function')throw new TypeError('dispatch_callback_required');if(presentation?.kind!=='ofes-workbench'||!Array.isArray(presentation.units))throw new TypeError('invalid_ofes_presentation');
 let current=presentation,mounted=[];const d=container.ownerDocument,root=make(d,'section','ofes-workbench');container.append(root);
 const run=async(action,payload={})=>{try{const next=await dispatch(action,payload);current=next?.presentation||next;draw();return current;}catch(err){onError(err);throw err;}};
 const button=(label,action,payload={},kind='secondary')=>{const b=make(d,'button',`ofes-action-button is-${kind}`,label);b.type='button';b.addEventListener('click',()=>void run(action,payload));return b;};
 const clear=()=>{for(const item of mounted)item.destroy();mounted=[];while(root.children?.length)root.children[0].remove();};
 const draw=()=>{
  clear();
  const scope=current.knowledge_scope||{};
  const scopeMissing=scope.available!==true;
  const summary=current.can_execute?'当前组合已就绪，可以执行。':(scopeMissing?'需要先选择可读取的 Workspace。':'当前关系或能力不足；请检查关系与资源状态。');
  const heading=make(d,'header','ofes-workspace-heading');heading.append(make(d,'div','ofes-workspace-eyebrow','PYTHON-OWNED COMPOSITION'),make(d,'h1','ofes-composition-title','工作空间'),make(d,'p','ofes-workspace-summary',summary));
  const tools=make(d,'div','ofes-workspace-tools');tools.append(button('寻找兼容关系','suggest_relations',{},'secondary'),button('注册文档写作单元','register_document_writer',{},'secondary'));heading.append(tools);root.append(heading);
  if(scopeMissing){const panel=make(d,'section','ofes-scope-warning');panel.append(make(d,'strong','','知识检索范围尚未配置'),make(d,'p','',scope.message||'请选择一个工作空间后再执行协作。'));panel.append(button('选择工作空间','select_workspace',{},'primary'));root.append(panel);}
  else {const panel=make(d,'div','ofes-scope-status',`知识范围：${scope.path||'已导入的知识资料'} · ${scope.sourceCount||0} 个来源`);root.append(panel);}
  if(current.error){const detail=current.error.detail?.error||{};const cause=current.error.cause||detail.message||current.error.message||current.error;const box=make(d,'div','ofes-error');box.append(make(d,'strong','','组合执行失败'),make(d,'div','',String(cause)));if(detail.element_id)box.append(make(d,'small','',`失败单元：${detail.element_id} · 操作：${detail.operation_id||'未知'} · 尝试：${detail.attempts||1} 次`));root.append(box);}
  const grid=make(d,'div','ofes-unit-grid');
  for(const unit of current.units){const card=make(d,'article','ofes-unit-card');mounted.push(mountElement(card,unit,{onError,invoke:async(_operation,payload)=>{const next=await run('execute',payload);return next.execution?.outputs?.[unit.element_id]||{};}}));grid.append(card);}
  root.append(grid);
  const relations=make(d,'section','ofes-relations-panel');relations.append(make(d,'h2','ofes-section-title','功能关系'));
  if(!(current.relations||[]).length)relations.append(make(d,'p','ofes-empty','目前没有已建立的关系。可以寻找兼容关系，再由你逐条授权。'));
  for(const relation of current.relations||[]){
   const row=make(d,'div',`ofes-relation-row is-${relation.state}`);const detail=make(d,'div','ofes-relation-detail');detail.append(make(d,'strong','',`${relation.source} → ${relation.target}`),make(d,'small','',`${relation.source_operation} → ${relation.target_operation} · ${relation.purpose||'功能连接'} · ${relation.state}`));row.append(detail);
   const actions=make(d,'div','ofes-relation-actions');
   const allowed=relation.allowed_actions||(
    relation.state==='proposed'?['authorize_relation','dissolve_relation']:
    relation.state==='active'?['suspend_relation','dissolve_relation']:
    relation.state==='suspended'?['resume_relation','dissolve_relation']:[]);
   const labels={authorize_relation:'授权并连接',pause_relation:'暂停',suspend_relation:'暂停',resume_relation:'恢复',recover_relation:'恢复到暂停',release_relation:'安全解除',dissolve_relation:'解除'};
   for(const action of allowed){const payload={relation_id:relation.id};if(action==='resume_relation'||action==='recover_relation')payload.authorized=true;actions.append(button(labels[action]||action,action,payload,action==='authorize_relation'||action==='resume_relation'?'primary':action==='release_relation'||action==='dissolve_relation'?'danger':'secondary'));}
   row.append(actions);relations.append(row);
  }
  root.append(relations);
  if(current.progress?.length){const panel=make(d,'section','ofes-runtime-panel ofes-progress');panel.append(make(d,'h2','ofes-section-title','运行进度'));for(const item of current.progress)panel.append(make(d,'p','ofes-progress-item',`${item.element_id} · ${item.status}`));root.append(panel);}
  if(current.data_sources?.length){const panel=make(d,'section','ofes-runtime-panel ofes-sources');panel.append(make(d,'h2','ofes-section-title','资料来源'));for(const item of current.data_sources)panel.append(make(d,'p','ofes-source-item',`${item.title||item.path||'来源'}${item.path?` · ${item.path}`:''}`));root.append(panel);}
  if(current.transfers?.length){const panel=make(d,'details','ofes-runtime-panel ofes-transfers');panel.append(make(d,'summary','','单元间数据传递'));const pre=make(d,'pre','ofes-json');pre.textContent=JSON.stringify(current.transfers,null,2);panel.append(pre);root.append(panel);}
  if(current.nested_composition){const panel=make(d,'details','ofes-runtime-panel');panel.append(make(d,'summary','','嵌套组合'));const pre=make(d,'pre','ofes-json');pre.textContent=JSON.stringify(current.nested_composition,null,2);panel.append(pre);root.append(panel);}
 };
 draw();return{element:root,get presentation(){return current;},async action(name,payload={}){return run(name,payload);},destroy(){clear();root.remove();}};
}
