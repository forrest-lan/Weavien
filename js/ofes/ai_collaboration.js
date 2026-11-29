/** Native AI-assistant helpers for choosing and presenting existing OFES compositions. */

export function shouldUseOFESCollaboration(goal, { mode = "auto", retrieval = "off" } = {}) {
  if (mode === "ofes") return true;
  if (mode === "direct") return false;
  const text = String(goal || "").trim().toLowerCase();
  if (!text) return false;
  const explicit = /(多能力|多步骤|协作|综合研究|深度研究|调研报告|资料综述|证据.{0,8}(报告|总结|分析))/.test(text);
  const capabilities = [
    /(检索|查找|搜索|资料|知识库|来源|引用|证据|research)/,
    /(分析|比较|归纳|总结|提炼|评估|核验|analyse|compare)/,
    /(撰写|生成|形成|输出|报告|方案|摘要|write|draft)/,
  ].filter(pattern => pattern.test(text)).length;
  const connected = /(然后|再|并且|同时|之后|基于|结合|并|、|以及)/.test(text);
  const retrievalRequested = retrieval === "knowledge" || retrieval === "mixed";
  return explicit || capabilities >= 3 || (capabilities >= 2 && (connected || retrievalRequested) && text.length >= 18);
}

function errorText(error, presentation) {
  const detail = presentation?.error?.detail;
  return [error, presentation?.error?.cause, presentation?.error?.message,
    detail?.error?.message, detail?.error?.code].filter(Boolean).join(" ");
}

export function collaborationErrorMessage(error, presentation = null) {
  const raw = errorText(error, presentation);
  const knowledgeErrors = [
    ["knowledge_store_missing", "知识索引文件不存在。请在知识库中重新建立索引。"],
    ["knowledge_store_uninitialized", "知识索引仍在初始化，请等待当前 Workspace 索引完成后重试。"],
    ["knowledge_index_empty", "当前 Workspace 的知识索引为空，请先加入资料或重建笔记索引。"],
    ["knowledge_scope_unavailable", "尚未选择可读取的 Workspace，OFES 没有扩大到其他目录。"],
    ["knowledge_no_match", "检索已正常完成，但没有找到与当前目标匹配的资料。请调整关键词或资料范围。"],
    ["knowledge_provider_unavailable", "Weavien 原有 RAG 服务当前不可用，请检查知识插件是否启用。"],
    ["knowledge_retrieval_failed", "资料检索过程中发生错误；技术详情和失败节点已保留在协作记录中。"],
  ];
  for (const [code, message] of knowledgeErrors) if (raw.includes(code)) return message;
  if (raw.includes("knowledge_sources_empty")) {
    return "没有找到与主题匹配的真实资料。请检查当前知识索引是否已建立、检索范围是否包含相关资料，并尝试更具体的主题或关键词。能力单元本身并未因此判定为故障。";
  }
  if (raw.includes("ai_provider_unavailable")) {
    return "AI 提供方当前不可用。请在 AI 设置中检查模型文件或服务配置；资料检索结果仍可保留。";
  }
  if (raw.includes("ai_model_not_loaded")) return "AI Provider 已配置，但模型文件不可用或尚未能加载。请检查当前模型设置。";
  if (raw.includes("ai_analysis_invalid_json")) {
    return "AI 分析返回了不符合协作契约的结构，无法安全传递给下一步骤。请重试；若持续出现，请检查当前模型的结构化输出能力。";
  }
  if (raw.includes("composition_execution_failed")) {
    const failed = /composition_execution_failed:([^:\s]+):([^\s]+)/.exec(raw);
    const where = failed ? `（${failed[1]} · ${failed[2]}）` : "";
    return `协作执行未完成${where}。任务详情中保留了已完成步骤和底层失败原因，可据此重试或缩小任务范围。`;
  }
  if (raw.includes("composition_authorization_required")) return "协作尚未获得用户授权，因此没有执行。";
  return raw || "协作执行失败，未返回可识别的原因。";
}

export function collaborationArtifacts(presentation = null) {
  const outputs = presentation?.execution?.outputs || {};
  const markdown = Object.values(outputs)
    .map(value => value?.document?.markdown || value?.markdown || value?.summary || "")
    .find(Boolean) || "";
  const sources = Array.isArray(presentation?.data_sources) ? presentation.data_sources : [];
  return { markdown: String(markdown), sources };
}
