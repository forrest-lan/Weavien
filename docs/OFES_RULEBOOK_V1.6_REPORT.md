# Weavien 2.0 — OFES Architecture Rulebook v1.6

日期：2026-11-07  
基线：`Weavien-2.0-Daily-Workbench-Template-Manager-v1.5-flat.zip`

## 本轮目标

将此前关于开放功能单元体系（OFES）的讨论正式写入源码文档，作为后续架构设计和开发约束；同时核验已有 OFES 原型与规则之间的差距。

## 新增/更新文件

- `docs/OFES_ARCHITECTURE_RULES.md`：正式长期架构规则，定义自治单元、外部交互契约、关系、轻量协调层、控制面/数据面分离、动态组合、安全、Weavien 既有边界和开发审查流程。
- `docs/OFES_GAP_REVIEW_V0.3.md`：对照现有源码列出当前能力、P0/P1/P2 差距和建议实施顺序。
- `docs/START_HERE.md`：增加 OFES 规则与差距清单入口。

## 重要结论

现有 OFES 已包含：
- Element Manifest / Operation Contract；
- FunctionalElement；
- OFESCoordinator；
- LocalEndpointDirectory；
- ElementRegistry / Composition；
- Document、AI、Storage 真实服务适配器；
- Document → AI → Storage 组合案例。

但仍是实验性本地组合原型。差距清单明确记录：
1. Composition 执行路径尚未严格受 coordinator 关系状态约束；
2. Composition 当前直接调用 Element，未统一经 EndpointDirectory；
3. 调用上下文传播不完整；
4. 布尔授权参数不是生产级授权凭证，副作用声明尚需策略执行；
5. 契约的错误、超时、取消、幂等和版本兼容语义不完整；
6. 组合部分失败和副作用补偿/审计尚未完整实现。

## 本轮代码影响

- 未修改 OFES 执行代码。
- 未修改 Document、AI、Storage、PluginRuntime、RuntimeBridge、Workspace、RAG、CM6 或 Daily Workbench 行为。
- 仅新增架构文档并更新开发者入口。

## 基线测试

在修改文档前，对 v1.5 源码运行：
- `python -m pytest -q tests`：303 passed，1 skipped，57 subtests passed。
- `node --test tests/*.test.cjs`：62 passed，0 failed。

本轮仅修改 Markdown 文档，不改变运行时代码；测试数字是源码基线，不是新增功能测试。

## 下一阶段

按 `docs/OFES_GAP_REVIEW_V0.3.md` 从 **v0.3a Relation-aware invocation** 开始：
- Composition 通过 endpoint 执行；
- 执行前验证所需关系仍为 active；
- 暂停/解除关系后阻止相关组合继续执行；
- 验证成员单元仍能独立运行。

完成后再处理调用上下文/权限和部分失败报告，不提前引入跨进程或跨设备复杂度。

## 未验证

- Windows GUI 与真实模型端到端。
- 跨进程、跨设备、远程身份与信任。
- 生产级授权凭证和不可信单元沙箱。
