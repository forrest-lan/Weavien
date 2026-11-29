# Knowledge Unit P1 独立运行测试报告

日期：2026-11-12

## 独立测试套件

文件：`tests/ofes/test_knowledge_unit_independent.py`

覆盖：

1. 有匹配结果及真实证据。
2. 无匹配结果为 completed/no_match，健康保持 healthy。
3. 中文自然语言 `weavien是什么`。
4. 中英文混合查询。
5. notes + knowledge 多来源检索。
6. Citation 身份、片段、唯一性验证。
7. 来源 path 授权收窄及越权拒绝。
8. 索引进行中。
9. 数据库不可用。
10. RAG 异常及后续查询恢复。
11. 暂停与恢复。
12. 停止后重新启动及多次执行。
13. 单元退出不关闭共享 RAG。
14. 无 Coordinator/Composition/Relation 时独立运行。
15. 原 OFES adapter 的 no_match 不再损害 Knowledge element health。
16. 服务不可用的结构化反馈。

## 实际命令与结果

### 针对性测试与相关回归

```text
python -m pytest -q tests/ofes/test_knowledge_unit_independent.py \
  tests/test_rag_workspace_scope_v240.py \
  tests/test_retrieval_compounds_v241.py \
  tests/ofes/test_v18_real_capabilities.py \
  tests/ofes/test_v233_unified_workbench.py

专项最终验收已迁移到 `tools/verify_knowledge_unit_standalone.py`；十项验收 10/10，相关 RAG 回归 43 passed。
```

### 全量 Python

```text
python -m pytest -q
506 passed, 4 skipped, 57 subtests passed
```

4 个 skipped 为测试套件的环境/条件跳过，没有失败。

### 全量 JavaScript

```text
node --test tests/*.test.cjs tests/*.test.mjs
tests 86; pass 86; fail 0; skipped 0
duration_ms 1285.9144
```

最终干净解压结果详见 `OFES_KNOWLEDGE_UNIT_P1_CLEAN_EXTRACTION_REPORT.md`；该报告明确区分源码测试、解压测试、真实 SQLite 与 GUI 人工测试。

### 真实仓库知识库 CLI

```text
python -m tools.run_knowledge_unit "weavien是什么" --mode mixed --limit 5
```

实际返回：

- execution_status: completed
- result_status: matched
- health_status: healthy
- 5 条 knowledge Citation
- 每条均包含 citationId、sourceId、真实 source path 和 snippet
- diagnostics.code: ready
- 真实索引状态：16 sources、790 chunks

终端抓取环境的 Windows code page 导致日志中的中文显示为乱码，但 JSON 字段、检索命中、sourceId/path/snippet 结构和测试内 UTF-8 断言均有效。

## 未使用的替代手段

- 未用 mock 结果冒充真实 CLI 验证。
- 故障分类测试使用可控 provider test doubles；真实匹配、SQLite 检索、Citation 和生命周期共享验证使用真实 RagService。
- 未创建第二个检索实现或替代数据库。

