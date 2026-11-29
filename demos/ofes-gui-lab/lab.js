import { mountOFESWorkbench } from "../../js/ofes/dynamic_ui_renderer.js";

let mounted = null;
const root = document.querySelector("#workspace-root");
const log = message => {
  const li = document.createElement("li");
  li.textContent = `${new Date().toLocaleTimeString()} · ${message}`;
  document.querySelector("#events").prepend(li);
};

async function hostApi() {
  if (globalThis.pywebview?.api?.ofes_presentation) return globalThis.pywebview.api;
  await new Promise((resolve, reject) => {
    const ready = () => {
      if (!globalThis.pywebview?.api?.ofes_presentation) return;
      clearTimeout(timer); window.removeEventListener("pywebviewready", ready); resolve();
    };
    const timer = setTimeout(() => reject(new Error("Python OFES host unavailable")), 15000);
    window.addEventListener("pywebviewready", ready); ready();
  });
  return globalThis.pywebview.api;
}

async function dispatch(action, payload = {}) {
  const api = await hostApi();
  const response = await api.ofes_action(action, payload);
  if (!response?.ok) throw new Error(response?.error || "OFES action failed");
  if (response.presentation?.error) log(`Python：${response.presentation.error.message}`);
  else log(`操作完成：${action}`);
  updateSidebar(response.presentation);
  return response;
}

function updateSidebar(presentation) {
  const units = document.querySelector("#unit-list"); units.replaceChildren();
  for (const item of presentation.units) {
    const box = document.createElement("div"); box.className = "unit";
    const name = document.createElement("strong"); name.textContent = item.title;
    const state = document.createElement("small"); state.textContent = `自治单元 · ${item.status.lifecycle}`;
    box.append(name, state); units.append(box);
  }
  const actions = document.querySelector("#relation-actions"); actions.replaceChildren();
  for (const relation of presentation.relations.filter(item => item.state !== "dissolved")) {
    const button = document.createElement("button");
    const action = relation.state === "proposed" ? "authorize_relation" :
      relation.state === "active" ? "suspend_relation" : "resume_relation";
    const label = relation.state === "proposed" ? "授权建立" : relation.state === "active" ? "暂停" : "恢复";
    button.textContent = `${label}：${relation.source} → ${relation.target}`;
    button.addEventListener("click", () => mounted.action(action,
      {relation_id: relation.id, authorized: true}));
    const row = document.createElement("div"); row.className = "relation-action-row"; row.append(button);
    if (relation.state !== "proposed") {
      const dissolve = document.createElement("button"); dissolve.className = "danger";
      dissolve.textContent = "解除";
      dissolve.addEventListener("click", () => mounted.action("dissolve_relation", {relation_id: relation.id}));
      row.append(dissolve);
    }
    actions.append(row);
  }
  const activeRelations = presentation.relations.filter(item => item.state === "active").length;
  document.querySelector("#counts").textContent = `${presentation.active_units.length} 个活动单元 · ${activeRelations} 条活动关系`;
  document.querySelector("#workspace-status").textContent = presentation.can_execute ? "输入条件满足后可执行" : "当前关系不足，禁止执行";
}

async function initialize() {
  const api = await hostApi();
  const response = await api.ofes_presentation();
  if (!response?.ok) throw new Error(response?.error || "OFES presentation unavailable");
  root.replaceChildren();
  mounted = mountOFESWorkbench(root, response.presentation, {
    dispatch, onError: error => log(`错误：${error.message}`),
  });
  updateSidebar(response.presentation);
  document.querySelector("#register-writer").addEventListener("click", () => mounted.action("register_document_writer"));
  document.querySelector("#suggest-relations").addEventListener("click", () => mounted.action("suggest_relations", {target_element:"unit.document-writer"}));
  document.querySelector("#save-document").addEventListener("click", () => mounted.action("save_document", {
    path: document.querySelector("#document-path").value, confirmed: true,
  }));
  log("Python Presentation 已加载");
}

initialize().catch(error => {
  console.error(error);
  document.querySelector("#workspace-status").textContent = `初始化失败：${error.message}`;
  const panel = document.createElement("pre"); panel.className = "init-error";
  panel.textContent = error.stack || error.message; root.replaceChildren(panel);
});
