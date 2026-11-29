# OFES v2.1.1 自治边界安全审计

## 身份与授权

- Element ID 相同但 ownership 改变：拒绝恢复。
- 版本、capabilities 或 operation schema/effect contract 改变：拒绝恢复。
- 恢复 proposal 的 `granted_permissions` 为空。
- 恢复、reauthorize、activate 分别测试；Authorized 状态不能执行，必须显式 Active。
- `revoke_relation_authorization` 将关系置为 Paused、清空授权者与 grant；后续 Composition 无 Active topology。
- 旧 `recover_relation` 兼容入口也会清空 grant 并标记 fresh authorization required；直接 resume 被拒绝。
- Coordinator 仍只持有 manifest、relation、lease 与状态证据，不持有 handler 或业务 payload。

## 副作用安全

- 非幂等副作用在 `max_retries=5` 下仍只调用一次。
- 非幂等超时记录 `verification_required` 和 `unknown_requires_provider_verification`。
- 显式幂等副作用在 `max_retries=1` 下最多两次，并记录 attempts=2。
- 重复 IPC response 不会再次调用业务操作；未知 response ID 被视为相关性破坏。

## 快照和恢复

- JSON envelope checksum 损坏拒绝加载。
- 同一 runtime 的旧 sequence 在当前 RecoveryManager 中拒绝。
- 同 sequence、不同内容拒绝。
- 同一快照重复调用保持幂等。
- 12 个并发恢复请求只得到一个 proposal ID。
- 第二个 proposal 注入中断后，重试只补齐缺失 proposal。

## 明确边界

anti-replay 高水位不是密码学身份认证，也不跨 RecoveryManager 进程持久化。攻击者若可同时改写 snapshot、checksum 和 host 状态，本层不能证明真实性；必须由 host 的受保护存储和身份系统补足。
