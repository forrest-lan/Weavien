# OFES v2.1.1 故障注入测试报告

## 测试工具

`tests/ofes/fault_injection.py` 是纯测试辅助工具，使用固定种子和 append-only `FaultEvent` trace。它不访问网络、用户配置、知识库或正式数据。

## 故障矩阵

| 场景 | 预期 | 结果 |
| --- | --- | --- |
| FunctionalElement crash/timeout/unreachable | health=degraded，run=idle，异常可审计 | 通过 |
| 长时间 busy → draining → stop | 状态依次明确，不接新任务，在途完成 | 通过 |
| Process 正常退出 | exit=0，endpoint unreachable | 通过 |
| Process 异常崩溃 | health=crashed，exit=17 | 通过 |
| Process 响应超时 | health=timed_out，通道关闭 | 通过 |
| 重复响应 | 已完成 ID 去重，不重复提交 | 通过 |
| 延迟响应 | deadline 内正常完成 | 通过 |
| 未知/乱序响应 | health=unreachable，关闭通道 | 通过 |
| 中间依赖故障 | 部分输出保留，下游不执行 | 通过 |
| snapshot 内容/校验和损坏 | RecoveryJournal 拒绝 | 既有测试通过 |
| owner/版本/能力/契约变化 | 不生成恢复提案 | 通过 |
| 重复/并发恢复 | 单一 Proposed，无 grant | 通过 |
| 恢复中断后重试 | 复用已生成提案，不重复，不激活 | 通过 |
| 多 Element 同时故障 | 仅相关关系失败 | 压力矩阵通过 |

新增故障注入文件执行结果：6 passed。整个 OFES 最终结果见最终测试报告。

无法安全模拟：当前进程被操作系统强杀后的跨平台父子进程处置。该项未标记为通过。
