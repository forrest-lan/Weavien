# OFES v2.1.0 已知问题

1. Composition 取消是安全边界协作取消，不会强制中断任意 in-process handler；handler 若永久阻塞，需要其 owner 提供可取消实现。
2. ProcessElement 能处理 invocation timeout 并终止子进程，但没有新增 OS 级 supervisor。父进程被操作系统强杀后的孤儿进程处置未做跨平台实测。
3. NDJSON 支持重复的已完成响应去重；跨进程 exactly-once 请求仍需 provider 持久化 idempotency key，当前协议不宣称 exactly-once。
4. Recovery Journal 的 SHA-256 用于损坏检测，不是签名或用户身份认证。
5. orphan lease 只报告并等待资源 owner 核查，不自动删除。
6. Windows 全量测试仍有一个 WinError 1314 symlink fixture 环境失败。
7. GUI、真实 AI、干净机器 Windows onedir 未验证。
