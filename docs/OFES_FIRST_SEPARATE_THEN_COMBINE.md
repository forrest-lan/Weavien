# Weavien OFES 实验：先离再合（第一轮）

状态：隔离原型，尚未接入产品运行时。

## 目的

验证自治功能元能否在不暴露内部实现的前提下，通过外部契约被发现、调用和组合；解除组合后，原有元仍然独立存在。

## 本轮边界

- 不替换现有 `PluginRuntime`，不增加第二套插件生命周期管理器。
- 不修改 CodeMirror 6、DocumentWorkspace、Host Workspace 文件 API、AI Provider 或现有导出器。
- 不改动 Weavien 启动流程和用户界面。
- 仅新增 `weavien.ofes` 实验包与隔离测试。
- 组合层只持有元素 ID、操作 ID 和字段映射，不取得元素内部 handler 或内部状态。

## 初步模型

- Element：独立功能实体，对外只呈现 manifest 与 operation。
- Contract：输入、输出、权限和副作用声明。
- Relation：一个操作的输出字段与另一个操作的输入字段之间的显式映射。
- Composition：由多个独立元素和关系形成的新功能单元。

## 验证场景

1. Document 元读取文档文本。
2. AI 元对文本进行摘要。
3. Storage 元保存摘要，并要求 `file.write` 权限。
4. Composition 将三者连接成文档摘要工作流。
5. 移除组合或其中一个元时，其余元保持独立可用。

当前测试使用隔离的确定性适配器验证架构语义，不调用真实 AI 模型，也不执行真实文件写入。下一阶段再将适配器连接到 Weavien 现有 DocumentCapability、AIService 和 Host Workspace API，并保留现有授权确认链。

## 未解决问题

- 组合中跨元失败时的补偿与部分完成状态。
- 远程元的身份、信任、超时、取消和重试语义。
- 契约版本兼容与能力验证。
- 有副作用操作的可信授权令牌和审计。
- 动态发现与关系生命周期。

## v0.1 协调层补充

参见 `docs/OFES_ARCHITECTURE_V0.1.md` 与 `docs/OFES_DECISIONS.md`。新增 `OFESCoordinator` 仅保存 Manifest 和 RelationRecord；`LocalEndpointDirectory` 独立解析并调用本地 endpoint，体现控制面/数据面分离。该代码仍是隔离实验，不接入产品启动流程。
