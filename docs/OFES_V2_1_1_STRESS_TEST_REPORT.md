# OFES v2.1.1 固定种子压力测试报告

固定随机种子：`211031`

| Element | 并发 Composition | 轮数 | 注入动作 | 结果 |
| ---: | ---: | ---: | --- | --- |
| 10 | 5 | 3 | fault/timeout/cancel/recover/ok | 通过 |
| 50 | 20 | 3 | fault/timeout/cancel/recover/ok | 通过 |
| 100 | 50 | 3 | fault/timeout/cancel/recover/ok | 通过 |

每轮使用确定性 shuffle 记录 `(composition_id, action, source_element)` trace。取消任务使用启动栅栏，确保注入发生在 invocation 已进入 Running 后，避免把线程调度差异误判为产品失败。

检查项：

- ok Composition 完成；fault/recover 未越过 Failed relation；timeout 与 cancel 状态准确。
- 每轮至少有一个无关 Composition 完成。
- 结束后 `running_execution_ids()` 为空。
- 所有测试关系的 lease 集合为空。
- recovery health check 不会自动恢复关系授权或激活。

压力文件结果：3 passed；单次执行约 0.36 秒，具备 CI 时间上限。

本测试只验证“未申请 lease 时不产生 lease 遗留”。带 release callback、过期和 release failure 的资源行为由既有 ResourceLease 专项测试覆盖；未宣称跨进程 durable lease 已实现。
