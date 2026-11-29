# Changelog

## 2.4.6 — Stable Workbench Consolidation

- Separated ordinary AI tasks from the read-only deep-retrieval Agent path.
- Added bounded host retrieval recovery for local models that do not emit tool calls.
- Validated citations against real source paths and snippets, with explicit no-match and failure states.
- Unified Workspace identity/policy with the Knowledge source registry without merging file and index ownership.
- Added incremental external-folder deletion detection while preserving original files.
- Isolated OFES from ordinary startup and aligned Direct Bridge resources with stable source UI.

## 2.4.5 — Natural-language query intent fix

- Fixed Chinese question phrases such as “是什么” being treated as mandatory evidence concepts.
- Queries such as `weavien是什么` now search by the meaningful term `weavien` while retaining strict evidence matching for actual topic concepts.
- Added regressions for direct workspace-note search and mixed RAG retrieval with citation paths.
- No change to Workspace scope, source permissions, index ownership, or OFES contracts.

# Changelog

## 2.4.4 — Workspace / Knowledge Source Unification

- Added stable per-Workspace identity in `.weavien/workspace.json`.
- Added persistent Knowledge Source Registry for Workspace, external folders and external files.
- Workspace is automatically registered as the default Knowledge Base source.
- External folder indexing and file import now register sources for unified management.
- Knowledge sidebar now reads the unified source registry.
- Reuses existing RagService, RagBridge, LocalKnowledgeService and FileSystemService.
- Desktop source launch entry: `py app.py`.

# Weavien 2.4.2 — OFES Knowledge Scope Preflight

- OFES `can_execute` 现在同时检查关系图和真实知识检索范围。
- 缺少 Workspace 时不再显示“当前组合已就绪”，并阻止知识组合执行。
- Overlay 增加“选择工作空间”操作，复用现有 Workspace 选择、RagBridge 刷新和笔记索引机制。
- 选定 Workspace 后显示当前知识范围和来源数量。
- 不使用应用根目录作为隐式知识读取范围，不新建 RAG 或文件服务。

## 2.4.1 Correctness Polish
- 修复资源释放回调超时后的并发重试风险。
- 修复中文复合检索的单概念误命中。
- 补齐 Lease Journal callback owner 元数据。
