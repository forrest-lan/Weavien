# Weavien OFES v2.1.1 架构验证报告

日期：2026-11-09  
交付名：`Weavien-2.1.1-OFES-Resilience-Verification`

## 基线证明

- 基线 ZIP：`Weavien-2.1.0-OFES-Autonomous-Runtime.zip`
- SHA-256：`abc2e8b979bb09b77fca279ba2e275e0e7889449e16ff1aef3313464c3bd0b07`
- ZIP 完整性：通过。
- 解包内容与实施前工作副本：1299/1299 文件逐文件 SHA-256 一致。
- 修改前 OFES：94 passed。

2.1.0 与 2.0.3 原始 ZIP 均保留，未覆盖。

## 已验证的架构结论

1. Element 的健康、运行和关系状态互相独立；busy/draining 不会被误记为 crash。
2. Element 故障只使包含它的 Active 关系失败；无关关系和 Composition 可继续完成。
3. Composition 的 invocation、取消标记、执行记录和错误状态按实例隔离；并发运行没有共享取消污染。
4. A→B→C 中 B 失败时，A 的已完成输出保留，C 不执行，结果不标记为完整成功。
5. 恢复提案不含旧 grant，恢复、重新授权和激活保持独立。
6. owner、Element ID、版本、能力声明或 operation 契约变化会使恢复不兼容。
7. 非幂等副作用超时进入 `verification_required`，不自动重试；显式幂等操作只按有限次数重试。
8. 同一 RecoveryManager 对同 runtime 的旧 checkpoint sequence 执行高水位拒绝；同一快照重复恢复保持幂等。
9. 并发重复恢复被串行化，只创建一个无授权 Proposed relation。

## 生产代码的最小修复

- `OFESCoordinator.revoke_relation_authorization`：清除 grant，阻止后续任务，不强杀已登记的在途任务。
- 兼容 `recover_relation` 仍返回 Paused，但现在清空旧授权；`resume_relation` 必须先经过 fresh reauthorization，不能借恢复复用历史 grant。
- Recovery snapshot 增加 `runtime_id`、递增 `checkpoint_sequence`、`captured_at`、ownership 和能力证据。
- RecoveryManager 增加实例内 anti-replay 高水位及重复恢复锁。
- CompositionEngine 增加 `verification_required` 和 `side_effect_state=unknown_requires_provider_verification`。
- CompositionEngine 对非标准异常路径也终结 execution record，避免遗留 `running`。

未新增基础原语、supervisor、全局故障域或特权中心。CM6、DocumentAPI、FileSystemService、AIService、RAG、PluginRuntime 及业务 Adapter 未修改。

## 证明层级

- 已由自动化证明：本报告“已验证的架构结论”各项。
- 已实现但验证范围有限：runtime-local anti-replay、协作式 in-process cancellation。
- 当前不能保证：跨进程重启后的持久 anti-replay、任意 handler 强制取消、分布式 exactly-once、操作系统强杀父进程后的跨平台孤儿回收。
