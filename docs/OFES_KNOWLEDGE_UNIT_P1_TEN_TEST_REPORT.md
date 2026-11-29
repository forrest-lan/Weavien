# Knowledge Unit P1 十项独立验收报告

日期：2026-11-12  
入口：`python tools/verify_knowledge_unit_standalone.py`  
结果：**10 passed，0 failed**

## 测试约束

验收脚本创建全新的临时目录、真实 Markdown 文件以及真实 SQLite/FTS 索引。脚本仅构造 `KnowledgeUnit`、`RagBridge`、`RagService` 和既有 `LocalKnowledgeService`。

脚本在执行期间拦截以下构造器；任何调用都会立即失败：

- `OFESCoordinator`
- `CompositionEngine`
- `RelationSpec`
- `Composition`

实际 forbidden constructor attempts：`[]`。`weavien.ofes.real_capabilities` 和 `app` 均未加载，因此未创建或启动 AI Analysis、Knowledge Summary 或 Workbench。

## 十项结果

| # | 测试 | 真实结果 |
|---|---|---|
| 1 | 独立启动 | created → active；provider 可用；`owns_provider=false` |
| 2 | 真实知识检索 | 临时 SQLite 写入真实 Markdown，返回 2 条真实片段 |
| 3 | 中文查询 | `weavien是什么` 返回 matched，3 条 Citation |
| 4 | 中英文混合 | `Weavien Markdown 工作台是什么` 返回 matched，来源包含 notes 与 knowledge |
| 5 | 正常无匹配 | `completed / no_match / healthy`，单元健康仍为 healthy |
| 6 | Citation 验证 | 每条引用均有 citationId、sourceId、真实存在的源文件路径，snippet 可在原文件中逐字定位 |
| 7 | 生命周期 | start → execute → pause → resume → execute → stop → start → execute 全部通过 |
| 8 | 共享服务隔离 | stop 后 bridge/service/SQLite 均可用，bridge 仍能直接返回 2 条 Citation |
| 9 | 授权边界 | 未授权路径返回 `knowledge_source_scope_not_authorized`；授权单文件收窄成功 |
| 10 | 完全脱离组合 | 组合构造尝试 0；manifest dependencies 为空；AI/摘要模块未加载 |

## 真实服务说明

测试 2、3、4、5、6、7、8、9 均使用真实 `RagService`、`LocalKnowledgeService` 与 SQLite 3.53.2，不使用 Mock RAG、占位 Citation 或开发工作区数据库。构造器拦截仅用于证明禁用的组合对象没有被创建，不替代检索服务。

运行环境：CPython 3.14.6，Windows 11。

