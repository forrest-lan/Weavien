# OFES v2.1.0 自治单元及 Adapter 更新清单

## 核心运行时

| 单元/Adapter | 更新 | 保持不变的边界 |
| --- | --- | --- |
| FunctionalElement | 双维状态、in-flight 计数、drain、recovery/rejoin | handler 与私有状态仍归 Element |
| ProcessElement | IPC 故障分类、重复响应去重、restart 重新握手 | 不成为通用进程管理器；command/cwd/env 仍由 provider 提供 |
| LocalEndpointDirectory | 继续作为本地 data-plane resolver | Coordinator 不进入调用数据路径 |
| OFESCoordinator | Element 状态证据、依赖关系局部隔离、恢复身份/版本/契约检查 | 不探测、不重启、不执行 Element |
| CompositionEngine | 独立执行记录、并发、取消、超时边界、有限安全重试 | 只执行 Active 关系，不绕过授权 |
| CapabilityRouter | 仅对无副作用或显式幂等 provider 执行 failover retry | provider lifecycle 仍由 host 管理 |
| RecoveryManager/Journal | 能力契约核查、故障历史证据 | 不恢复旧 grant、不激活、不清理孤儿资源 |
| ResourceLeaseManager | 无代码改动，沿用 v2.0.2 owner/TTL/release 语义 | release failure 继续保留资源占用证据 |

## Weavien 权威 Adapter

Platform、Editor、Document、AI、Knowledge、Daily Templates、Workspace、Storage 与 PluginRuntime Adapter 均未重写。它们继续使用既有 DocumentAPI、Editor Bridge、FileSystemService、AIService、RagBridge、PluginRuntime、ContentRegistry、FormatParserRouter 和 ExportRegistry。
