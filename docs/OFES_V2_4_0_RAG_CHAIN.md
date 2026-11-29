# Weavien 2.4.0 — AI Knowledge / RAG 真实链路报告

## 1. 端到端链路

```
UI (ai_dialog / OFES view)
 → runtime.call(ofes_action / ofes_presentation)
 → NativeShellAPI / DirectShellAPI → RuntimeBridge
 → AutonomousWorkbenchService.action()
 → unit.knowledge (real_knowledge_element)
 → RagBridge.retrieve_diagnostic
 → RagService.retrieve
 → LocalKnowledgeService.search (SQLite FTS5 + LIKE 回退 + rerank)
 → citation N*/K*
 → unit.analysis (real_ai_analysis_element → 同一个 AIService)
 → 严格 JSON 校验（最多一次恢复）→ facts 必须绑定有效 citation
 → unit.summary → preview（不写文件）
 → save_document → FileSystemService（动态当前 Workspace，覆盖需二次确认）
```

## 2. 本轮修复的真实缺陷

### 2.1 Workspace 切换残留旧索引

原实现只在新 Workspace 目录内执行 `prune_sources_under`，旧 Workspace 的 note 行
永远不会被删除，切换后仍可检索到旧资料，citation 也会指向旧路径。

修复（复用原 SQLite 索引，不建新库、不建新扫描器）：

- `LocalKnowledgeService.prune_sources_outside(root, keep_paths)`：删除不在当前
  Workspace 内或已不在当前文件列表中的 note 行（只删索引，不删原文件）。
- `LocalKnowledgeService.prune_all_note_sources()`：Workspace 被清空时清空 note 域。
- `weavien/product_plugins/rag_knowledge.py::sync_notes()`：`notes.reindex` 同时执行
  目录内清理、越界清理；无 scope 时清空；返回值新增 `scope` 与 `removed`。
- `RuntimeBridge` 原有的 workspace 切换 → `RagBridge.refresh_workspace()` 路径不变。

### 2.2 错误分类不可区分

新增并区分：

| 代码 | 含义 |
|------|------|
| `knowledge_provider_unavailable` | RagService 未注册 |
| `knowledge_store_missing` | 索引库文件缺失 |
| `knowledge_index_in_progress` | 后台笔记索引仍有排队/在途（不再误报未初始化） |
| `knowledge_store_uninitialized` | 尚未完成首次索引尝试 |
| `knowledge_scope_unavailable` | 未配置 Workspace |
| `knowledge_index_empty` | 已配置 scope 但索引为空 |
| `knowledge_index_failed` | 最近索引任务失败或笔记索引报错 |
| `knowledge_no_match` | 有索引但无匹配 |
| `knowledge_database_error` | SQLite 损坏/读取错误 |
| `knowledge_retrieval_failed` | 其他检索异常 |

`RagService.index_status()` 现在返回 `lastError` 与 `indexJob`（jobId/state/phase/error），
供诊断与 UI 使用。

## 3. 事实/推断与 citation

- `real_ai_analysis_element` 仍只接受合法 JSON；最多一次恢复；第二次失败明确报错。
- facts/risks 中的 citation 必须属于本次检索返回的 citationId 集合；无有效 citation 的
  fact 会被降级到 inferences 并标记 `reason=model_fact_without_valid_source`。
- 无证据时 `knowledge.search` 直接抛出 `knowledge_no_match` 等明确错误，不调用模型。
- `provider.realModelOutput` 仅在 `AIService` 非 mock 时为 true；测试替身不会被计入。

## 4. 本轮真实执行结果

### 4.1 真实 RAG 端到端（无模型）

```
python tools/verify_v240_e2e.py --mode rag
```

真实 SQLite/FTS 索引与真实 `RagService`/`RagBridge`：

- `retrievalCode = ready`
- `sources = 2`，`citationIds = [N1, N2]`
- 全部 citation 有 id、snippet、path/title，ID 唯一稳定
- 无匹配查询返回 `knowledge_no_match`（不编造）
- `realModelOutput = false`，`modelInvoked = false`

### 4.2 测试替身全链路（明确不是真实模型）

`python tools/verify_v240_e2e.py --mode full-test-double`：

- 2 个真实检索来源，facts 全部绑定有效 citation
- preview 不写文件（`previewWroteFile=false`，`save.saved=false`）
- 保存经 `FileSystemService` 写入当前 Workspace，文件真实存在
- `realModelOutput=false`、`mockProvider=true`、`provider=deterministic-test-double`

### 4.3 真实模型模式

`python tools/verify_v240_e2e.py --mode full`：

```
{"ok": false, "mode": "full", "reason": "ai_provider_unavailable",
 "provider": "llama.cpp", "realModelOutput": false}
```

本环境没有可用 GGUF / llama.cpp 运行时，**未执行真实模型 E2E**，脚本如实返回退出码 2。
不会把测试替身或 RAG-only 结果记为真实模型通过。

## 5. 未验证

- 用户私有 Workspace 与私有知识库未读取、未测试。
- 真实小模型连续两次无效 JSON 的行为仅在测试替身/既有 mock 中覆盖。
- Windows GUI 内的知识库侧栏点击流未实测（GUI 环境不可用）。
