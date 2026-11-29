# OFES v2.1.1 已知问题与回滚

## 已知限制

1. in-process handler 的取消是安全边界协作取消，无法安全强杀永久阻塞的任意 Python 调用。
2. anti-replay 高水位仅存在于当前 RecoveryManager；跨进程持久防重放尚未实现。
3. Recovery Journal SHA-256 不是签名、身份认证或真实性证明。
4. ProcessElement 不提供跨平台 OS supervisor；父进程被强杀后的孤儿进程回收未验证。
5. exactly-once 外部副作用需要 provider 持久幂等键，本版本只执行安全停止和待核实标记。
6. 随机压力测试没有模拟真实网络、真实 AI、GUI 或非空 durable lease。
7. Windows symlink fixture 仍可能因 WinError 1314 环境权限失败。

## 回滚版本

- 2.1.0：`Weavien-2.1.0-OFES-Autonomous-Runtime.zip`，SHA-256 `abc2e8b979bb09b77fca279ba2e275e0e7889449e16ff1aef3313464c3bd0b07`
- 2.0.3：`Weavien-2.0-OFES-v2.0.3-autonomous-recovery-flat.zip`，SHA-256 `af1da0cf84e7fb9d00a0cc5729c56c65c08c5d072b7b071fc67813adc7841202`

两个原始 ZIP 均不可覆盖。

## 回滚步骤

1. 停止 Weavien 及 host 管理的 ProcessElement。
2. 保留用户文档和配置，归档当前源码与 recovery journal。
3. 在空目录解压目标扁平 ZIP，不覆盖用户数据目录。
4. 不把 2.1.1 的 checkpoint sequence 当成旧版本执行命令；回滚后重新生成 checkpoint。
5. 执行对应版本 OFES 专项测试。

本轮未迁移文档、知识库、插件或业务 Adapter 数据格式。
