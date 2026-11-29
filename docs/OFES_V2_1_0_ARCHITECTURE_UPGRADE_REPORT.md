# Weavien OFES v2.1.0 架构升级报告

日期：2026-11-09  
交付名：`Weavien-2.1.0-OFES-Autonomous-Runtime`

## 基线与范围

唯一基线为 `Weavien-2.0-OFES-v2.0.3-autonomous-recovery-flat.zip`。基线 ZIP 共 1290 个文件，解包目录逐文件 SHA-256 比对结果为 1290/1290 一致；基线 ZIP SHA-256 为 `af1da0cf84e7fb9d00a0cc5729c56c65c08c5d072b7b071fc67813adc7841202`。原 ZIP 保留在源码目录上一级，未覆盖。

本轮没有修改 CM6、Editor Bridge、DocumentAPI/DocumentWorkspace、FileSystemService、AIService、RagBridge/RagService、PluginRuntime/ContentRegistry、FormatParserRouter 或 OfficeExportService/ExportRegistry。

## 架构变化

- Element 将健康状态与运行状态分开：健康为 normal/degraded/timed_out/unreachable/crashed/recovering，运行状态为 idle/busy/draining/stopped。
- FunctionalElement 支持停止接收新调用、排空在途调用、恢复检查和重新加入；在途任务有计数且不会静默消失。
- OFESCoordinator 只记录 provider 上报的状态与关系元数据。故障只把包含该 Element 的 Active 关系切为 Failed，不触碰无关关系或 Element 内部实现。
- CompositionEngine 为每次调用保存独立 invocation ID、composition ID、状态、起止时间、节点尝试次数、部分输出、错误和可恢复节点。多个 Composition 可并发执行。
- 取消与总超时在节点安全边界生效。已经进入 Element 的调用不会被协调器强杀；完成后停止下游并保留执行证据。
- 有限重试只允许无副作用操作，或由 provider 显式声明 `idempotent=True` 的操作。外部副作用默认禁止重试。
- ProcessElement 对 timeout、transport unavailable、non-zero exit 和 owner close 分别分类；重复的已完成响应可去重，未知响应 ID 仍视为协议破坏；restart 必须重新握手校验 Element ID 与版本。
- Recovery snapshot 增加能力/操作契约签名和故障证据。恢复提案要求当前身份、版本和契约一致；历史记录不会变成命令，不恢复旧权限，不自动激活关系。

## 权力边界

没有新增 supervisor、全局故障域或超级 Coordinator。进程启动/重启仍由 Element provider 发起；Coordinator 只接受状态报告并管理受影响关系。资源释放继续由 ResourceLeaseManager 与资源 owner callback 负责，恢复层不会删除孤儿资源。

## 118 原语上限

未新增基础原语。新增内容是已有 Element、Relation、Composition、Lease、Recovery Journal 的状态和执行记录组合，不建立第二套插件、进程、文件或索引系统。
