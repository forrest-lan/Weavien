# OFES v2.1.0 回滚说明

## 回滚基线

- 文件：`Weavien-2.0-OFES-v2.0.3-autonomous-recovery-flat.zip`
- SHA-256：`af1da0cf84e7fb9d00a0cc5729c56c65c08c5d072b7b071fc67813adc7841202`
- 基线 ZIP 保留在 v2.1.0 工作目录上一级，未覆盖。

## 完整回滚

1. 停止 Weavien 和仍由 host 持有的 ProcessElement。
2. 保留用户数据与恢复日志，不把源码 ZIP 解压到用户数据目录。
3. 将 v2.1.0 当前源码另行归档。
4. 在空目录解压 v2.0.3 扁平 ZIP；ZIP 根即源码根。
5. 运行 v2.0.3 OFES 专项测试确认恢复到 87 passed 的本机基线。

## 数据兼容

本轮没有迁移文档、工作区、插件、知识库或用户配置格式。Recovery snapshot 增加的是可选元数据；v2.0.3 不应使用 v2.1.0 snapshot 作为执行输入。回滚后应重新生成 v2.0.3 checkpoint，不复用任何旧授权结果。
