# Weavien 2.3.3 RAG 集成报告

## 真实调用链

`unit.knowledge` → 共享 `RagBridge.retrieve_diagnostic` → 已注册的 `RagService`
→ 原 reference / workspace notes SQLite FTS 索引 → 原分块、评分与 citation 映射。

没有新增数据库、扫描器、分块器或检索器。产品插件在注册已有 `RagService` 时，
同时把现有 Workspace provider 与 `notes.reindex` 回调绑定给 `RagBridge`。
Workspace 激活或退出时，`RuntimeBridge` 通知同一 bridge 刷新；检索边界最多等待
现有后台索引队列 3 秒，不另建同步索引流程。

## 诊断分类

诊断结果保留以下独立代码，不再统一折叠为 `knowledge_sources_empty`：

- `knowledge_store_missing`
- `knowledge_store_uninitialized`
- `knowledge_index_empty`
- `knowledge_scope_unavailable`
- `knowledge_no_match`
- `knowledge_provider_unavailable`
- `knowledge_retrieval_failed`

返回资料保留 source kind/id、文档与 revision、路径、标题层级、片段、分数、
字符位置和 citation ID。检索只使用已配置 Workspace 与已有知识库，不扫描其他目录，
也不修改原文件。

## 验证

集成测试使用真实临时 SQLite/FTS 索引和 Markdown 文件验证检索、来源与 citation；
另分别验证无 Workspace、空索引与正常检索无匹配。完整真实端到端验证也通过了同一
RAG 实现。
