# OFES v2.1.0 故障隔离与恢复协议

## 故障路径

1. Element/provider 观察到 timeout、unreachable、crashed 或 recovery 状态并上报。
2. Element 停止接收新任务；已经登记的调用进入排空，结果或错误必须写入 Composition 执行记录。
3. Coordinator 仅将以该 Element 为端点的 Active 关系标记为 Failed。其他关系与 Composition 保持可运行。
4. Composition 记录最后完成节点、部分输出、失败节点、尝试次数和是否可安全重试。副作用非幂等节点标为不可自动恢复。
5. Lease 仍由原 owner 释放。失败或孤儿 lease 只进入 reconciliation finding，不能由恢复日志驱动删除。

## 恢复与重新加入

1. Provider 自主重启或重新附加 Element，并进入 Recovering/Draining。
2. 校验 Element ID、版本、能力和 operation 契约；ProcessElement 还必须完成新进程握手。
3. 检查关系两端当前契约和相关 lease 是否均安全释放。
4. RecoveryManager 只生成新的 Proposed relation；旧 relation grant 不复制。
5. 由明确 actor 重新验证权限并产生新的 Authorized 状态。
6. Activate 是独立、显式步骤。授权成功不等于激活。
7. 任一步失败只保留 finding/failed relation，不回滚或污染其他单元。

## 取消、超时和重试

- 取消和 Composition 总超时为 cooperative safe-boundary 语义：不强杀正在执行的任意 handler。
- ProcessElement 的 IPC 响应超时会隔离并终止该故障子进程，避免未知结果的同一通道继续接单。
- `side_effects=False` 可在有限次数内重试。
- `side_effects=True` 只有显式 `idempotent=True` 才可重试；否则失败后交给用户/provider 决定。
- 重复的已完成 response ID 可丢弃；未知 response ID 会关闭通道，防止请求/响应串线。
