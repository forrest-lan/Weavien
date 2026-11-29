# OFES Knowledge Unit P1 独立架构审计报告

日期：2026-11-12  
基线：Weavien 2.4.5 现有源码  
范围：仅 Knowledge Unit；未改 AI Analysis、Knowledge Summary 或关系协议

## 结论

改造前，真实检索能力已经位于共享的 `RagBridge/RagService`，但可用的 OFES 入口只由三单元 Workbench 构造，且 `knowledge_no_match` 在 Knowledge handler 内被抛成 `RuntimeError`。Knowledge 的能力本身不需要 AI Analysis 或 Knowledge Summary，但缺少具有自身状态、生命周期和结构化结果的独立边界。

改造后，`KnowledgeUnit` 可在没有 Coordinator、CompositionEngine、RelationSpec 和其他业务单元的情况下运行。它借用现有 `RagBridge`，不拥有、不解绑也不关闭 `RagService`。原三单元组合仍保留；现有 Knowledge adapter 改为调用自治单元，并仅将真正的 `knowledge_no_match` 作为正常输出。

验收修复后，`weavien.ofes` 对 `real_capabilities` 使用兼容的惰性导出。原 `from weavien.ofes import build_real_workbench` 接口不变，但导入独立 Knowledge Unit 时不再预加载 AI Analysis、Knowledge Summary 或 Workbench 实现。

源码打包统一使用 `tools/package_source_release.py` 的根相对排除规则。根目录运行时 `knowledge/` 被排除，而 `services/knowledge/` 的五个真实源码文件被列为必需资源，缺少任意一个都会使打包失败。

## 现有实现审计

### FunctionalElement 与生命周期

- `FunctionalElement` 构造后直接进入 `active`，支持 `pause/resume/stop`，并跟踪 accepting、in-flight、run state 与 health。
- handler 任意异常都会把通用 OFES health 置为 `degraded`。
- 原实现停止后没有 restart 操作；这是通用元素既有行为。本专项没有修改通用生命周期，以避免影响其他元素。
- 新 `KnowledgeUnit` 自己拥有 `created/active/paused/stopped` 生命周期，支持 stopped 后 `start()`，并将健康状态独立表达为 `healthy/degraded/unavailable`。

### ElementManifest 能力声明

- 原真实 Knowledge manifest 声明 `knowledge.search`、`knowledge.retrieve`、`source.trace`、`knowledge.read` 和本地索引资源。
- 新自治 manifest 声明 `knowledge.query`，新增 `standalone.execute`，`dependencies=()`，资源明确标记为 borrowed shared local index。
- 自治能力仅为只读检索；索引和来源管理没有被混入该能力。

### Knowledge handler

- 原 handler 直接调用 `RagBridge.retrieve_diagnostic("mixed", ...)`。
- 原 handler 对 `code != ready` 一律抛异常，因此 `knowledge_no_match` 被错误归入故障。
- 新 handler 通过 `KnowledgeUnit.execute()` 获得结构化结果。`no_match` 返回空 sources、`status=no_match`，Knowledge FunctionalElement health 保持 normal。
- scope/store 不可用与数据库/RAG 故障仍走明确错误通道；未改变旧 Workbench 对这些错误的诊断语义。

### RAG 边界

- `RagBridge` 是稳定宿主句柄，插件激活时绑定共享 `RagService`。
- `RagService` 继续唯一拥有两个 `LocalKnowledgeService`（reference 与 notes）、SQLite 索引、后台 note queue 和 folder indexing job。
- 新单元未建立平行 RAG、SQLite、索引或文件扫描路径。
- `KnowledgeUnit.stop()` 只停止单元接收请求，不调用 bridge unbind 或 service close。

### Workspace 与外部来源

- Workspace notes 仍由现有 `note_space.list_files()` 和 `configured_directory()` 提供；切换 Workspace 时现有同步逻辑会清除范围外的 note 索引行。
- 外部文件夹/文件仍由 `KnowledgeSourceRegistry` 和 RAG plugin 的显式 add/import/index 命令进入索引。
- registry remove 只删除 registry/index 记录并返回 `filesDeleted=false`；不会删除原文件。
- 自治单元不暴露扫描、导入、写入、删除或扩大 Workspace 的操作。每次查询可用 mode/source_ids/paths 进一步收窄已有授权范围，不能借此添加索引来源。

### Citation

- Citation 仍由 `RagService._citations()` 从真实搜索行生成，包含 citationId、sourceKind、sourceId/documentId、path、snippet、heading 与字符位置。
- 自治单元验证 citationId 唯一、来源身份非空、snippet 非空，并按可选授权 source_ids/paths 过滤。
- 无法通过验证的引用不会进入 results/citations；若仍有有效引用则为 `partial`，否则也不会伪造 matched。

### Coordinator 与 CompositionEngine

- `build_real_workbench()` 仍构造 Knowledge、AI Analysis、Knowledge Summary，注册到 Coordinator/EndpointDirectory，并建立 Knowledge→Analysis→Summary 关系。
- 默认 `require_user_authorization=False` 时，构造器仍以 `local-user` 建立关系；此既有组合授权策略未在 P1 改动。
- CompositionEngine 仅在组合执行路径使用。独立 `KnowledgeUnit.execute()` 不导入或调用 Coordinator、CompositionEngine 或 RelationSpec。
- 原组合依旧会在 Knowledge no_match 后由未修改的 AI Analysis 因空 sources 终止；Knowledge 自身不再被标为故障。这保留了组合的既有“无证据不分析”业务逻辑。

## 权限审计

- 检索：manifest/legacy adapter 继续要求 `knowledge.read`；自治实例只借用已由 Workspace/Knowledge Base 授权并建立的索引，可选 policy/request scope 只能收窄。
- 索引：不属于 KnowledgeUnit 的 operation，仍由 RAG plugin 既有命令和 plugin 权限管理。
- 来源管理：不属于 KnowledgeUnit 的 operation，仍由 source registry/plugin 命令管理；移除来源与删除原始文件保持分离。
- 文档写入/删除：KnowledgeUnit 无相应能力、handler 或 side effect。

## 状态语义

| 情况 | execution_status | result_status | health_status |
|---|---|---|---|
| 有真实证据 | completed | matched | healthy |
| 真正无匹配 | completed | no_match | healthy |
| 索引进行中 | completed | indexing | healthy |
| 部分引用被拒绝 | completed | partial | degraded |
| provider/数据库不可用 | failed | unavailable | unavailable |
| 临时 RAG 异常 | failed | unavailable | degraded |
| 已取消 | cancelled | unavailable | 保持当前健康状态 |

## 复用接口

- `RagBridge.retrieve_diagnostic/retrieve/available`
- `RagService` 与两个既有 `LocalKnowledgeService`
- `ElementManifest/OperationContract/ResourceRequirement`
- 原 `real_knowledge_element` 作为组合兼容 adapter
- 既有 Workspace note scope、KnowledgeSourceRegistry 与 PluginRuntime

