"""Independent native window for Daily Workbench Markdown templates."""
from __future__ import annotations

from hosts.window_appearance import appearance_snapshot, embed_appearance

import json
from threading import RLock, Thread


class DailyTemplateAPI:
    def __init__(self, owner):
        self._owner = owner

    def appearance_snapshot(self):
        return appearance_snapshot(self._owner.bridge)

    def initial_state(self):
        return self._owner.initial_state()

    def manager_state(self):
        return self._owner.bridge.daily_template_manager_state()

    def template_list(self):
        return self._owner.bridge.daily_template_list()

    def template_read(self, template_id):
        return self._owner.bridge.daily_template_read(template_id)

    def template_save(self, template_id, name, content):
        return self._owner.bridge.daily_template_save(template_id, name, content)

    def template_delete(self, template_id):
        return self._owner.bridge.daily_template_delete(template_id)

    def template_set_default(self, template_id):
        return self._owner.bridge.daily_template_set_default(template_id)

    def template_apply(self, template_id):
        return self._owner.bridge.daily_template_apply(template_id)

    def daily_template_open_in_editor(self, template_id):
        return self._owner.bridge.daily_template_open_in_editor(template_id)

    def daily_template_editor_status(self, request_id):
        return self._owner.bridge.daily_template_editor_status(request_id)

    def close_window(self):
        return self._owner.close()


class DailyTemplateWindow:
    def __init__(self, bridge, *, create_window=None):
        self.bridge = bridge
        self.window = None
        self._create_window = create_window
        self._seed = {"currentPlan": "", "currentTemplateId": "daily.default"}
        self._ready = False
        self._lock = RLock()

    def initial_state(self):
        with self._lock:
            self._ready = True
            return dict(self._seed)

    def open(self, seed=None):
        seed = seed if isinstance(seed, dict) else {}
        with self._lock:
            existing = self.window
            self._seed = {
                "currentPlan": str(seed.get("currentPlan") or ""),
                "currentTemplateId": str(seed.get("currentTemplateId") or "daily.default"),
            }
            if existing is None:
                if self._create_window is None:
                    import webview
                    create = webview.create_window
                else:
                    create = self._create_window
                self._ready = False
                self.window = create(
                    "Weavien · 每日工作模板", html=DAILY_TEMPLATE_HTML,
                    width=900, height=720, min_size=(640, 520), resizable=True,
                    js_api=DailyTemplateAPI(self),
                )
                self.window.events.closed += self._closed
                return {"ok": True, "native": True}
            ready = self._ready
        existing.show()
        if ready:
            script = "window.dailyTemplateManagerOpen(" + json.dumps(self._seed, ensure_ascii=True) + ")"
            self._post_js(existing, script)
        return {"ok": True, "native": True}

    @staticmethod
    def _post_js(window, script):
        try:
            run_js = getattr(window, "run_js", None)
            if callable(run_js):
                Thread(target=lambda: run_js(script), name="weavien-daily-template-ui", daemon=True).start()
                return True
            return False
        except Exception:
            return False

    def close(self):
        with self._lock:
            window = self.window
        if window is not None:
            window.destroy()
        return {"ok": True}

    def _closed(self):
        with self._lock:
            self.window = None
            self._ready = False

    def shutdown(self):
        with self._lock:
            window = self.window
            self.window = None
            self._ready = False
        if window is not None:
            window.destroy()


DAILY_TEMPLATE_HTML = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>每日工作模板</title>
<style>
:root{font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:var(--wv-ui-text);background:var(--wv-ui-bg);font-size:14px}
*{box-sizing:border-box}body{margin:0;padding:22px}h1{font-size:21px;margin:0 0 6px}p{color:var(--wv-ui-muted);margin:0 0 18px}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 250px;gap:16px}
.panel{background:var(--wv-ui-panel);border:1px solid var(--wv-ui-border);border-radius:var(--wv-radius-md);padding:16px;min-width:0}
h2{font-size:14px;margin:0 0 12px;color:var(--wv-ui-text-strong)}.list{display:flex;flex-direction:column;gap:7px}
.item{display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;text-align:left;padding:12px;border:1px solid var(--wv-ui-border);border-radius:var(--wv-radius-sm);background:var(--wv-ui-panel);color:inherit;cursor:pointer}
.item:hover{background:var(--wv-ui-hover)}.item.active{background:var(--wv-ui-active);border-color:var(--wv-ui-accent)}
.item small{display:block;color:var(--wv-ui-muted);margin-top:4px}.default{font-size:11px;color:var(--wv-ui-accent);margin-left:6px}
.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
button.action{border:1px solid var(--wv-ui-border);border-radius:var(--wv-radius-xs);background:var(--wv-ui-bg);padding:9px 12px;cursor:pointer;color:var(--wv-ui-text)}
button.primary{background:var(--wv-ui-active);border-color:var(--wv-ui-border)}button.danger{color:var(--wv-ui-danger)}
button:disabled{opacity:.45;cursor:default}.status{min-height:24px;margin-top:12px;color:var(--wv-ui-muted);font-size:13px}
.hint{font-size:12px;line-height:1.6;color:var(--wv-ui-muted)}
@media(max-width:650px){body{padding:12px}.layout{grid-template-columns:1fr}}
</style></head><body class="wv-standalone">
<h1>每日工作模板</h1><p>模板是独立的 Markdown 文件，仅用于首次创建每日记录。编辑模板不会替换已有工作记录。</p>
<div class="layout">
<section class="panel"><h2>模板列表</h2><div id="list" class="list"></div>
<div class="actions"><button id="new" class="action primary">新建模板并在编辑器打开</button><button id="refresh" class="action">重新扫描</button></div>
</section>
<section class="panel"><h2>模板操作</h2><div id="selected-name">请选择一个模板</div>
<div class="hint" id="hint">编辑操作会切换到主编辑器标签页。内置模板会先复制为自定义模板，不会修改程序资源。</div>
<div class="actions">
<button id="edit" class="action primary">在主编辑器中编辑</button>
<button id="apply" class="action primary" hidden>应用到今天</button>
<button id="default" class="action">设为新建默认</button>
<button id="delete" class="action danger">删除模板</button>
<button id="close" class="action">关闭</button>
</div><div id="status" class="status" role="status"></div>
</section></div>
<script>
(() => {
 const $=id=>document.getElementById(id);
 let templates=[], selected=null, seed={currentPlan:"",currentTemplateId:"daily.default"};
 let defaultId="daily.default";
 const api=()=>window.pywebview?.api;
 const status=t=>$("status").textContent=t;
 function render(){
   $("list").replaceChildren();
   templates.forEach(t=>{
     const b=document.createElement("button");b.className="item"+(selected?.id===t.id?" active":"");
     const left=document.createElement("span"),name=document.createElement("strong"),sub=document.createElement("small");
     name.textContent=t.name;sub.textContent=t.builtin?"内置模板 · 编辑时自动另存为":"自定义 Markdown 文件";
     left.append(name,sub);b.append(left);
     if(t.id===defaultId){const tag=document.createElement("span");tag.className="default";tag.textContent="默认";b.append(tag);}
     b.addEventListener("click",()=>{selected=t;render();});
     $("list").append(b);
   });
   $("selected-name").textContent=selected?selected.name:"请选择一个模板";
   $("edit").disabled=!selected||opening;$("apply").disabled=!selected;
   $("default").disabled=!selected||selected.id===defaultId;
   $("delete").disabled=!selected||selected.builtin;
 }
 async function loadList(){
   const r=await api().template_list();if(!r?.ok)throw Error(r?.error||"读取模板列表失败");
   templates=r.templates||[];
   const state=await api().manager_state();defaultId=state?.defaultTemplateId||defaultId;
   if(!selected||!templates.some(t=>t.id===selected.id))selected=templates.find(t=>t.id===seed.currentTemplateId)||templates[0]||null;
   else selected=templates.find(t=>t.id===selected.id);
   render();
 }
 async function refresh(){try{await loadList();status("模板列表已更新。");}catch(e){status(e.message||String(e));}}
 let opening=false;
 async function openInEditor(id){
   if(opening)return;
   opening=true;$("edit").disabled=true;$("new").disabled=true;
   status("正在请求主编辑器打开模板…");
   try {
     const r=await api().daily_template_open_in_editor(id);
     if(!r?.ok)throw Error(r?.error||"无法准备模板文件");
     // Track the copy so a retry does not create another copy of a builtin.
     if(r.id!==id){await loadList();selected=templates.find(t=>t.id===r.id)||selected;render();}
     const deadline=Date.now()+15000;
     while(Date.now()<deadline){
       const result=await api().daily_template_editor_status(r.requestId);
       if(result.state==="opened"){
         status("已在主编辑器打开模板。");
         await api().close_window();return;
       }
       if(result.state==="failed")throw Error(result.error||"主编辑器未能打开模板");
       await new Promise(resolve=>setTimeout(resolve,150));
     }
     throw Error("未收到主编辑器打开确认，请检查主窗口后重试。");
   }catch(e){status(e.message||String(e));}
   finally{opening=false;render();$("new").disabled=false;}
 }
 async function editSelected(){if(selected)await openInEditor(selected.id);}
 $("new").onclick=async()=>{
   if(opening)return;
   try{
     const r=await api().template_save(null,"新建模板","# 新建模板\n\n## 今日方向\n\n## 重点任务\n\n## 备注\n");
     if(!r?.ok)throw Error(r?.error||"创建模板失败");
     await loadList();selected=templates.find(t=>t.id===r.id)||null;render();
     await openInEditor(r.id);
   }catch(e){status(e.message||String(e));}
 };
 $("refresh").onclick=()=>void refresh();
 $("edit").onclick=()=>void editSelected();
 $("apply").onclick=async()=>{
   if(!selected)return;
   if(seed.currentPlan.trim()&&!confirm("应用模板将替换今天当前的安排，是否继续？"))return;
   const r=await api().template_apply(selected.id);status(r?.ok?"已将模板应用到今天的安排。":(r?.error||"应用失败"));
 };
 $("default").onclick=async()=>{
   if(!selected)return;const r=await api().template_set_default(selected.id);
   if(!r?.ok){status(r?.error||"设置默认模板失败");return;}
   defaultId=selected.id;render();status("已设为全局默认模板。");
 };
 $("delete").onclick=async()=>{
   if(!selected||selected.builtin)return;
   if(!confirm("删除模板文件「"+selected.name+".md」？历史每日记录不会被修改。"))return;
   const r=await api().template_delete(selected.id);if(!r?.ok){status(r?.error||"删除失败");return;}
   selected=null;await refresh();status("模板已删除。");
 };
 $("close").onclick=()=>api().close_window();
 window.dailyTemplateManagerOpen=async next=>{seed={...seed,...(next||{})};await refresh();};
 window.addEventListener("pywebviewready",()=>{void api().initial_state().then(s=>{seed=s||seed;return refresh();}).catch(e=>status(e.message||String(e)));});
})();
</script></body></html>"""

DAILY_TEMPLATE_HTML = embed_appearance(DAILY_TEMPLATE_HTML)
