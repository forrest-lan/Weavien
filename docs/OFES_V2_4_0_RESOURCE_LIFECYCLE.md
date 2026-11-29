# Weavien 2.4.0 — Resource Lease / Release Callback 状态机

## 1. 状态

```
                 acquire
                   │
                   ▼
   ┌──────────── ACTIVE ◄──────────── renew (version+1)
   │                │
   │  过期检测       │ request_release            force_release
   ▼                ▼                               │
 EXPIRED ──────► RELEASE_REQUESTED ─────────────┐   │
   │                │                            │   │
   │                ▼                            │   ▼
   └──────────► RELEASING ──callback ok──► RELEASED
                    │
        callback 失败│超时 / unbound
                    ▼
             RELEASE_FAILED ──backoff──► RETRY_PENDING
                    │                         │
                    └────attempt cap──────────┴──► FAILED_TERMINAL
```

| 状态 | 含义 | 仍占用资源键 |
|------|------|--------------|
| `active` | 已获取，未过期 | 是 |
| `expired` | 已过期，但尚未释放 | 是 |
| `release_requested` | 已登记释放意图（幂等键生成） | 是 |
| `releasing` | 回调执行中 | 是 |
| `released` | 回调成功或无需回调 | 否 |
| `release_failed` | 回调异常/超时，可退避重试 | 是 |
| `retry_pending` | 等待退避或等待 handler 重新绑定 | 是 |
| `failed_terminal` | 达到尝试上限或被审计化强制终止 | 是（显式保留） |

非法转换（例如 `released → active`）抛出 `illegal_lease_transition:<from>-><to>`。

## 2. 关键性质

### 2.1 过期不等于释放

- `expire()` 只把 `active` 置为 `expired`，不执行回调、不计入 released。
- `reap_expired()` 才会尝试释放；失败得到 `release_failed`，绝不报告成功。

### 2.2 幂等释放

- 同一 lease 重复 `release()`：状态 `released` 时直接返回，不再次执行回调。
- `release_key = lease_id:generation` 作为稳定幂等键写入审计与日志。

### 2.3 Fencing / generation

- 每个 `resource_key` 维护单调 generation；新租约 generation+1。
- `lease.fence_token = resource_key#generation`。
- `release(..., generation=旧值)`、`renew(..., generation=旧值)` 抛
  `PermissionError("stale_lease_generation")`。
- 迟到回调成功返回时会再次核对当前 generation，不一致则抛错且不把新租约标记为 released。

### 2.4 Release Callback

- 每次尝试记录 `attempt`、`outcome`、`error`、`timestamp`、`callback_id`、`generation`。
- `callback_state`：`not_registered / bound / unbound / running / succeeded / failed / timed_out`。
- 支持超时（`callback_timeout` 或调用级 `timeout`）：超时记为
  `release_callback_timeout`，回调线程不阻塞状态机。
- 失败退避：`min(cap, base * 2^(attempt-1))`，默认 base 0.25s、cap 30s、上限 5 次。
- 达到上限由 `retry_due_releases` 置 `failed_terminal` 并写入审计。
- 「未注册 handler」与「无回调」严格区分：无回调 = 可释放；
  已登记 `release_handler` 但当前进程未绑定 = `retry_pending/unbound`，绝不报告成功。
- 回调重试不会恢复关系授权：租约层与关系授权层完全分离，恢复关系仍必须重新授权。

### 2.5 持久化与重启

- `LeaseJournal`（SQLite，WAL）：仅存 id、关系、资源描述、generation、版本、状态、
  时间戳、attempts、`callback_id`、`callback_owner`、`callback_state`、terminal。
- 不序列化任何 Python 函数/可调用对象/请求载荷。
- 重启时 `restore_from_journal()`：
  - `releasing` / `release_requested` → `retry_pending`，`last_error=interrupted_release`；
  - 已过期 `active` → `expired`；
  - 未重新绑定的 handler → `callback_state=unbound`；
  - 返回 `{restored, interrupted, expired, unboundHandlers, handlerIds}`。
- schema 版本 2；对旧表执行 `ALTER TABLE ADD COLUMN` 向前兼容迁移，并提供
  `backup_to()` 做迁移前/回滚副本。

## 3. 生产接线

`app.py` 将 `USER_DATA/ofes/leases.sqlite3` 传入 `build_weavien_ofes_runtime`。
启动时 `OFESCoordinator.recover_leases()` 恢复证据并执行一次过期清理；
日志库损坏时捕获异常、降级为内存租约，不阻塞应用启动。

## 4. 并发隔离的边界

- 单进程内：RLock 保护状态；回调在锁外执行；同一 lease 的并发 release 由
  `releasing` 状态拒绝并抛 `lease_release_in_progress`。
- 多协调器/多进程：SQLite WAL 提供日志级并发，但**未实现跨主机分布式锁或共识**。
  本版本不声称分布式一致性，也不引入 Redis/消息队列。
