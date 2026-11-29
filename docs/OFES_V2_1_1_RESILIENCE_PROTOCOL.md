# OFES v2.1.1 韧性与恢复安全协议

## 故障状态转换表

| 事件 | Element health | run state | 相关关系 | Composition | 自动重试 |
| --- | --- | --- | --- | --- | --- |
| 正常待机 | normal | idle | Active | 可执行 | 不适用 |
| 正在执行 | normal | busy | Active | Running | 否 |
| 排空 | 当前 health | draining | 不接新任务 | 当前节点完成后停止 | 否 |
| 普通 handler 失败 | degraded | idle | 可由策略继续/暂停 | Failed，保留部分输出 | 仅安全操作 |
| IPC 超时 | timed_out | stopped | 依赖关系 Failed | Timed-out | 仅无副作用/幂等 |
| 非幂等副作用超时 | timed_out | stopped/idle | 依赖关系 Failed | Verification-required | 禁止 |
| 失联 | unreachable | idle/stopped | 依赖关系 Failed | Failed | 仅安全 failover |
| 崩溃 | crashed | stopped | 依赖关系 Failed | Failed | 仅安全操作 |
| 恢复检查 | recovering | draining | 保持 Failed | 不执行 | 否 |
| 身份/契约核查完成 | normal | idle | 仍保持 Failed | 不自动恢复 | 否 |

## Composition 隔离

- 每个 invocation 使用独立 Event、deadline、partial execution 和错误记录。
- 取消与总超时只在安全节点边界停止后续节点，不声称撤销已经进入 Element 的调用。
- 一个共享 Element 失败会影响所有真实依赖关系；不依赖它的 Composition 不受影响。
- `running_execution_ids()` 必须在任务终止后为空。

## 授权边界

恢复顺序为：身份/版本/能力/契约核查 → Proposed → fresh Authorized → explicit Active。任一步均不能隐式完成下一步。撤权后 grant 立即清空，新的 begin-invocation 被拒绝；已经登记的调用按安全边界结束。

## 幂等和副作用

- `side_effects=False`：允许调用方配置有限重试。
- `side_effects=True, idempotent=False`：默认禁止重试。
- `side_effects=True, idempotent=True`：provider 明确承担幂等契约后，才允许有限重试。
- 超时只表示未收到确定响应，不表示操作未执行。非幂等超时必须进入待核实状态。
- 重复的已完成 response ID 可去重；未知或乱序 response ID 关闭 IPC 通道。

## 快照说明

SHA-256 仅检测意外损坏，不是身份认证、签名或真实性证明。checkpoint sequence 的高水位只在当前 RecoveryManager 实例内有效；持久防重放仍依赖 host 保护恢复元数据。
