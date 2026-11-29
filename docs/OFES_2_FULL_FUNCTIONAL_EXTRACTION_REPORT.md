# Weavien 2.0 — OFES 全功能抽离报告

日期：2026-11-08

## 结论

本轮在现有 Python OFES Runtime 上完成增量升级，没有新建插件系统、文件系统、文档索引或编辑器。主应用启动后，核心服务、工作台能力和所有已安装插件均在同一个 `ElementRegistry`、`OFESCoordinator` 与 `LocalEndpointDirectory` 中可发现；插件加载和 OFES 关系仍是两个独立生命周期。

## 源码审计结论

- 编辑器：CodeMirror 6 仍是 selection、cursor、viewport、transaction 与 measurement 的唯一权威；Python `Editor Element` 只调用 DocumentAPI 的快照和 proposal 边界。
- 文档：`DocumentWorkspace` / `DocumentAPI` 继续持有文档操作权威；没有第二份文档内容。
- 文件：读写仍由 `FileSystemService` 与 `HostRuntime` 完成；Storage/Workspace Element 只是 Adapter。
- AI：继续调用现有 `AIService`；没有替换 provider、推理或授权逻辑。
- Knowledge：继续调用现有 `RagBridge` / `RagService`；没有建立第二份索引。
- 插件：`PluginRuntime` 继续负责 install/activate/deactivate/dispose，`ContentRegistry` 继续负责内容扩展。OFES Adapter 不启动或卸载插件。
- Presentation：Python 返回元素目录、关系、状态、历史与允许动作；JavaScript 只渲染并转发动作。
- 发现的发布缺口：Direct Bridge 资源原先落后于 `index.html`；已重新生成。原导入器只支持 DOCX/DOCM/PDF；已在同一导入服务上补齐 TXT/Markdown 与批量接口。

## 实现

1. `ElementManifest` 增加 Ownership、Dependencies、State Contract、Presentation、Concurrency 与 Primitive Type，全部有兼容默认值。
2. `FunctionalElement` 对有副作用或声明串行/独占的 operation 使用同一元素实例上的锁，不复制服务实例。
3. `OFESCoordinator` 增加现代关系状态、关系历史、显式权限、Coupling Context、在途计数、安全释放、失败与恢复；v1.x 的 `suspend/dissolve` API 继续保留。
4. `Composition` 与 `CompositionEngine` 在执行时登记/释放关系在途任务；释放开始后不再接收新任务。
5. 新增 PluginRuntime Adapter。每个已安装插件成为一个 `plugin.<plugin-id>` 元素；command 调用仍经过 `PluginRuntime.run_command`，贡献读取仍经过 `PluginRuntime.contribution`。
6. 新增确定性的 Intent-to-Composition 基础服务。自然语言只产生透明搜索词；实际方案必须经过输入输出契约、依赖、权限与关系验证，授权后才激活并保存。
7. 主 Presentation Contract 升级到 `ofes.presentation/2.0`，包含完整 catalog 和逐关系 `allowed_actions`。Renderer 不计算拓扑、权限或执行计划。

## 数据与兼容性

- 未修改用户数据库格式、settings 格式、workspace recovery 格式或原始文档格式。
- 未修改 CodeMirror bundle。
- 未删除旧接口。
- 旧关系状态 API 仍产生 `suspended/dissolved`，新安全 API 产生 `paused/releasing/decoupled/failed`。
- 插件停用会让其 Adapter 变为 unavailable；解除关系不会停用插件。

详细清单、协议、测试和回滚分别见：

- `docs/OFES_2_AUTONOMOUS_ELEMENT_CATALOG.md`
- `docs/OFES_2_RELATION_LIFECYCLE.md`
- `docs/OFES_2_TEST_REPORT.md`
- `docs/OFES_2_ROLLBACK.md`
