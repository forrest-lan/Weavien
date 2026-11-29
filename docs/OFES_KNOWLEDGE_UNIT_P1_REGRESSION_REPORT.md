# Knowledge Unit P1 原有功能回归报告

日期：2026-11-12

## 改造前基线

```text
python -m pytest -q tests/test_rag_workspace_scope_v240.py \
  tests/test_retrieval_compounds_v241.py \
  tests/ofes/test_v18_real_capabilities.py \
  tests/ofes/test_v233_unified_workbench.py

28 passed in 3.01s
```

## 改造后

- 源码树相关 Knowledge/RAG/OFES/打包测试：60 passed，1 个环境条件跳过。
- 源码树全量 Python：506 passed，4 skipped，57 subtests passed。
- 全量 JavaScript：86 passed，0 failed。
- Python 语法编译检查通过。

干净解压目录再次执行：

- 十项独立验收：10/10。
- 相关 RAG 回归：43 passed。
- Python 全量：506 passed，4 skipped，57 subtests passed。
- JavaScript 全量：86 passed，0 failed。
- app 导入与 HTTP server 启动通过。
- 独立 CLI 使用真实临时 SQLite 返回 matched 和真实 Citation。

## 行为兼容性

- `py app.py` 保持唯一日常应用启动入口，未修改 `app.py`。
- Coordinator、CompositionEngine、RelationSpec 保留。
- AI Analysis 和 Knowledge Summary handler 未修改。
- Workspace、Knowledge Base、PluginRuntime、RagBridge/RagService 的所有权关系未修改。
- 原三单元组合的匹配结果结构仍提供 research/sources/provider/retrievalState。
- scope unavailable、index empty、index failed、数据库/RAG 故障仍保留原组合诊断。
- 唯一预期语义变化：真正的 `knowledge_no_match` 在 Knowledge adapter 中正常返回空 sources，Knowledge element health 不降级；未修改的 Analysis 随后继续以 `knowledge_no_match` 阻止无证据分析。
- `AutonomousWorkbenchService/build_real_workbench` 改为包级惰性导出，公开导入接口不变；全量测试未发现回归。

## 原功能影响判断

没有发现非预期回归。UI、CM6、文档 API、索引格式、来源管理、AI 分析与摘要业务均未改动。

