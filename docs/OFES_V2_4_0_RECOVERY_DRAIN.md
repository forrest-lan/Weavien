# Weavien 2.4.0 — Failure Recovery / Drain Guarantee 报告

## 1. Drain 协议

`OFESCoordinator.drain_relation(relation_id, actor, timeout, cancel_in_flight)`：

1. 关系 `active → draining`，立即拒绝新的 `begin_invocation` 与 `acquire_lease`
   （返回 `relation_not_accepting_tasks:draining` / `relation_not_accepting_leases:draining`）。
2. 追踪**在途调用身份**而不是布尔值：`_invocations[relation_id][token] = count`，
   `in_flight_invocations()` 返回 `{count, tokens}`。
3. 等待所有在途调用结束；超时返回 `{drained: false, reason: in_flight_drain_timeout,
   inFlight, inFlightTokens}`，不伪报成功。
4. 释放在场全部租约（回调在协调器锁外执行）。
5. 执行一次到期重试 `retry_due_releases`。
6. 仅当 `inFlight == 0` 且 `pendingRelease == 0` 且 `failed == 0` 且
   `terminalFailure == 0` 时返回 `drained: true`；否则给出
   `reason = in_flight_drain_timeout | resource_release_failed | release_pending`
   以及 `failedLeases`、`leaseCounts` 证据。
7. 可重复调用：已 `decoupled/dissolved` 直接返回 `drained: true, reason=already_released`；
   并发 drain 由 `_cleanup_in_progress` + Condition 串行化，结果一致。
8. Drain 不自动解耦：`release_relation` 仍按原语义执行 drain → 释放 → 解耦；
   解耦后保留历史事件。

## 2. 强制终止

`force_release_relation(relation_id, actor, reason)`：

- 必须提供 actor，否则 `PermissionError("forced_release_identity_required")`。
- 对未终止租约调用 `force_release`（状态 `failed_terminal`，保留资源键）。
- 关系事件 action 为 `forced-release`，detail 含 `{forced: true, reason}`，
  并写入 `faults` 审计；与正常 Drain 的可观察结果不同，不伪装成 drain。
- `drain_evidence()` 只记录成功 drain；强制终止不会产生 drained 证据。

## 3. 失败恢复

- 局部失败只影响所属关系：租约释放失败 → 该关系 `failed`，
  其他关系与单元继续工作。
- 恢复前核对真实外部状态：重启后 `releasing` 只会变成 `retry_pending`，
  必须重新执行真实回调成功后才进入 `released`；不依据数据库状态假定资源已释放。
- 资源释放恢复与关系授权恢复分离：`resume_relation` / `reauthorize_relation`
  要求 `relation_resources_not_released` 检查通过，并重新走 validate → authorize → activate，
  不会因租约重试成功而自动恢复授权。
- 未完成 recovery 由既有 `RecoveryManager` 快照/提案/重新授权流程处理；
  本版本在 `recovery_snapshot()` 中新增 `drain` 证据块
  （in_flight、invocations、lease_counts、verified），仍只作为证据，不被解释为命令。

## 4. 已验证场景（自动化）

- 在途调用存在时 drain 超时证据；结束后再次 drain 成功。
- 3 个并发 drain 结果一致且幂等。
- 两个租约的释放回调都在 `drained` 之前执行。
- 释放失败时 drain 返回失败证据；退避到期重试成功后 drain 成功。
- 有未绑定 handler 的租约时 drain 永不报告成功。
- 强制终止的可审计差异。
- 重启后中断 release 的恢复与重新绑定。
- 过期与 renew 并发竞争后状态自洽。
- 同一资源 6 线程并发 acquire 只有一个赢家。
- 两个协调器共享日志：恢复只读证据，活锁语义为单进程（不做分布式承诺）。
