# OFES 下一阶段架构核验与差距清单

日期：2026-11-07  
核验基线：Weavien 2.0 Daily Workbench Template Manager v1.5 源码  
目的：将 `OFES_ARCHITECTURE_RULES.md` 与当前实现对照，确定下一步最小、可验证的开发顺序。

## 结论

当前 OFES 已有真实 Weavien 服务适配和一个组合原型，足以继续验证“先离再合”。但当前实现仍处于实验性本地组合阶段，不能描述为完整的开放功能单元运行环境。

本轮只增加架构规则和差距核验文档，不修改 OFES 执行代码，不宣称下列缺口已修复。

## 当前已有实现

| 能力 | 当前代码位置 | 现状 |
|---|---|---|
| 单元契约 | `weavien/ofes/contracts.py` | Manifest、输入输出类型、权限、副作用基础字段 |
| 单元封装 | `weavien/ofes/element.py` | handler 私有化，调用前后验证 payload |
| 协调控制面 | `weavien/ofes/coordinator.py` | Manifest 登记、发现、关系提议/激活/暂停/解除 |
| 本地端点 | `weavien/ofes/coordinator.py` | `LocalEndpointDirectory` 独立保存和调用 endpoint |
| 组合 | `weavien/ofes/composition.py` | 组合输入、步骤绑定、输出校验、解除 registry 关系 |
| Weavien 适配 | `weavien/ofes/weavien_adapters.py` | Document、AI、Storage 复用既有服务 |
| 实际应用组合 | `weavien/ofes/weavien_adapters.py` | Document → AI → Storage 摘要流程 |
| 资料发现 | `js/daily/daily_workbench.js` | 现有 Knowledge/RAG 检索并将来源交给 AI 面板 |

## 需要处理的差距

### P0 — 关系与执行路径一致性

当前存在两套关系表示：
- `OFESCoordinator` 中的 `RelationRecord`，具有 proposed/active/suspended/dissolved 状态；
- `ElementRegistry` 中的 `Relation` 集合，供 `Composition` 校验/登记。

当前 `Composition.invoke()` 主要依据自身 steps 直接调用 `FunctionalElement.invoke()`；它不检查 coordinator 中对应关系是否仍 active，也不通过 `LocalEndpointDirectory` 解析端点执行。

因此，关系暂停/解除与实际执行路径之间还没有形成强一致约束。

下一步要求：
1. 让组合执行路径基于有效关系。
2. 端点调用成为数据面唯一入口。
3. relation suspend/dissolve 后，相关组合调用必须被拒绝或进入明确的降级状态。
4. 解除关系不能销毁成员单元。
5. 增加“暂停/解除后调用被拒绝、单元仍可独立调用”的测试。

### P0 — 授权语义

`FunctionalElement.invoke()` 检查 operation 声明的权限，但 `side_effects` 目前主要是描述字段，尚未形成完整策略执行。
`OFESCoordinator.activate_relation(authorized=True)` 接受布尔授权参数；这只是原型级授权开关，不是不可伪造的授权凭证，也未绑定 GUI 确认记录。

下一步要求：
1. 明确授权主体、目标单元、操作、权限集合和有效期/调用范围。
2. 组合不得继承成员的全部权限。
3. 每个副作用操作在调用时重新检查权限。
4. Storage 写入必须继续走 Weavien 现有用户确认流程。
5. 不把布尔值称为生产级授权机制。

### P1 — 数据面与调用上下文

`LocalEndpointDirectory.invoke()` 接受 context 并传入 endpoint，但 `FunctionalElement.invoke()` 当前 handler 调用没有将 context 继续传入 handler；`Composition.invoke()` 直接调用 Element，绕开 EndpointDirectory。

下一步要求：
- 明确 context 的传播边界；
- 保留 invocation ID、授权信息和追踪元数据；
- 让所有传输适配器遵守同一调用语义；
- 不让业务 handler 访问协调器私有状态。

### P1 — 契约表达能力

当前 schema 主要支持基础类型字符串（string/number/integer/boolean/object/array/any），尚未表达：
- 可选字段与默认值；
- 嵌套对象结构和数组元素结构；
- 语义约束与数据分类；
- 错误类型/错误输出；
- 超时和取消；
- 幂等性与重试安全；
- 版本兼容策略。

不应一次性建设庞大通用 schema 系统。先选一个最小必要子集，并由真实组合案例驱动。

### P1 — 组合失败与副作用记录

当前组合按顺序调用步骤；发生异常时，没有统一的执行记录描述：
- 哪一步失败；
- 哪些步骤已完成；
- 哪些副作用已发生；
- 是否可补偿；
- 用户应如何继续或撤销。

下一步先增加执行报告和部分完成状态，不要假设所有副作用都能自动回滚。

### P2 — 身份、可信度与跨边界运行

当前实现是本地 Python 进程内适配器，不是安全沙箱。尚未实现外部单元的身份认证、远程信任、跨进程协议、跨设备发现和网络故障模型。

这些属于后续阶段，不应在 P0/P1 之前引入。

## 建议的最小实施顺序

1. **v0.3a：Relation-aware invocation**
   - 组合步骤通过 endpoint 执行；
   - 执行前验证所需关系 active；
   - suspend/dissolve 后阻止组合继续调用；
   - 验证成员单元仍可独立运行。

2. **v0.3b：Invocation context and permission**
   - context 从组合入口传到 endpoint 和 operation；
   - 操作级权限检查；
   - 副作用声明与策略执行一致；
   - 不替代 GUI 用户确认。

3. **v0.3c：Execution report**
   - 记录步骤状态、输出引用、错误和副作用；
   - 支持部分完成报告；
   - 不虚构自动回滚。

4. **v0.3d：Knowledge Discovery composition**
   - 把现有检索能力适配为 Knowledge Element；
   - 把 AI 摘要能力适配为 AI Element；
   - 通过契约连接来源证据与摘要；
   - 结果先进入可审阅草稿；
   - 保存仍由用户确认并复用现有 Document/Storage 能力。

## 本轮验证基线

在未修改执行代码前，对 v1.5 源码运行：
- `python -m pytest -q tests`：303 passed，1 skipped，57 subtests passed。
- `node --test tests/*.test.cjs`：62 passed，0 failed。

这些结果是本轮开始时的基线，不代表本轮新增文档经过了产品 GUI 验收。Windows GUI、真实模型推理和跨设备能力仍未验证。


## v0.3 implementation update (2026-11-07)

Implemented: composition execution is gated by active coordinator relationships and dispatched through the endpoint directory; dissolve blocks the composition; endpoint detach suspends dependent relationships; step-level partial execution traces preserve original exception types.

Still open: remote endpoints, cancellation/timeouts, idempotency enforcement, authenticated provider identity, distributed compensation/transactions, and signed/trust-ranked manifests. See `OFES_V0.3_RELATIONSHIP_DRIVEN_EXECUTION_REPORT.md`.
