# Capability Gateway Architecture

`CapabilityGateway` 是现有 OFES 对外的一条薄入口，不拥有服务实例、Registry、Coordinator 或权限数据。

## 三种模式

1. 原生直通：`gateway.direct()` 按 Operation Contract 找到唯一现有 Element，使用同一 Adapter/服务实例调用。适用于单一 AI、RAG、读取、导出等操作。
2. OFES 协作：`gateway.propose()` 复用 `IntentCompositionService` 做契约计划；`activate()` 只有在明确 actor 和完整 permissions 后才复用 `OFESCoordinator` 建立/授权关系并交给现有 Composition 执行。
3. 动态扩展：插件仍由唯一 `PluginRuntime` 管理，并通过既有 plugin adapter 注册到相同 Element/Capability Registry；Gateway 无需主程序按插件 ID 分支。

## 实例与权威边界

- AI：`HostRuntime.ai` → `weavien.ai`，直通/Composition 不创建第二模型实例。
- RAG：product plugin 绑定的 `RagBridge` → `weavien.rag`，不创建第二索引。
- 文档：DocumentAPI 只创建可预览 Proposal；CM6 继续独占最终事务。
- 文件：FileSystemService 执行真实 I/O；Gateway 只验证 operation permission，Adapter 再验证逐项 `confirmed`。
- 导入导出：复用 `MarkItDownImportService`、`OfficeExportService` 和 PluginRuntime 已注册格式。

## 事件

Gateway 向既有 `EventBus` 发布 `ofes:event`，包含 source、UTC timestamp、correlationId、elementId、operationId 和状态。事件来自真实调用边界；不合成虚假进度。Composition 的详细 execution/relation history 继续来自现有 Coordinator/CompositionEngine。

## AI 助手

AI 助手新增执行模式。OFES 协作先调用 `ofes_collaboration_plan` 展示单元、职责、关系与权限；用户确认后 `ofes_collaboration_execute` 才逐关系授权并执行。Markdown 结果回到原助手；替换/插入仍走既有 Proposal/CM6 确认链。保存报告仍是独立确认操作。

