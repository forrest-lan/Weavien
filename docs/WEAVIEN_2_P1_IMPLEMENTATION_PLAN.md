# Weavien 2.0 P1 实施评估与连续交付计划

评估日期：2026-11-05

依据：`docs/WEAVIEN_2_PHASE1_ARCHITECTURE_AUDIT.md` 及当前源码。本计划只覆盖 Daily Workbench 插件化，不实现 Python Worker、通用 Agent 或 MCP。

## 1. 实施判断

最低风险方案不修改 `PluginRuntime`、`PluginManifest`、Document/Revision/Proposal、Workspace、CM6 或知识库核心：

1. 新建一个内置 Python 产品插件，声明 `daily.workbench` panel contribution，并使用现有 `PluginRuntime` 的 `user_toggleable`、activate/deactivate/dispose。
2. 新建一个显式 Shell adapter，把已知 panel ID 映射到现有 `setupDailyWorkbench()`。它只消费 contribution 快照，不建立第二个插件管理器，也不开放任意 JS 注入。
3. 为现有 Daily controller 增加幂等 `dispose()`，负责静态 DOM listener、AI stream listener、活动 AI 请求和异步结果失效。
4. `js/main.js` 不再直接无条件初始化 Daily；由 contribution 同步负责启停。现有 HTML/CSS 保持不变，以保留 UI 和布局。

### 当前调用链

```text
当前：main.bootstrap -> setupDailyWorkbench -> HostRuntime/DocumentProtocol/Editor

目标：app.build_application
  -> PluginRuntime.activate(weavien.daily-workbench)
  -> panel contribution daily.workbench
  -> DocumentProtocol shell snapshot/watcher
  -> Daily Shell adapter.sync()
  -> setupDailyWorkbench / handle.dispose
```

Direct Bridge 继续由 `tools/build_bridge_assets.cjs` 从同一个 `index.html` / `js/main.js` 入口生成，因此新增 JS adapter 会被 esbuild 静态收集；PyInstaller 已收集整个 `js`、`css`、`public` 树，不需要新增大型依赖或新的打包系统。

## 2. 文件与规模评估

| 文件 | 操作 | 预计规模 | 复杂度 | 说明 |
|---|---|---:|---|---|
| `weavien/product_plugins/daily_workbench.py` | 新增 | 25–45 行 | 低 | Manifest、panel descriptor、user toggle |
| `weavien/product_plugins/__init__.py` | 视需要修改 | 0–5 行 | 低 | 仅在公共导出确有需要时修改 |
| `app.py` | 修改 | 5–15 行 | 低 | 组合根安装 Daily plugin |
| `js/plugins/daily_workbench_plugin.js` | 新增 | 60–100 行 | 中 | 已知 ID 的 Shell 生命周期 adapter |
| `js/daily/daily_workbench.js` | 修改 | 50–100 行 | 中高 | listener 跟踪、取消、异步失效、幂等 dispose |
| `js/main.js` | 修改 | 15–35 行 | 中 | 移除无条件初始化，接入 contribution sync/pagehide |
| `tests/test_daily_workbench_plugin.py` | 新增 | 70–120 行 | 中 | Manifest、注册、启停、卸载、组合根 |
| `tests/daily_workbench_plugin.test.cjs` | 新增 | 100–180 行 | 中 | adapter 启停、重复 sync、dispose |
| `tests/daily_workbench.test.cjs` | 修改 | 30–70 行 | 中 | controller dispose 与异步/AI 清理 |
| `tests/test_daily_workbench_contract.py` | 修改 | 15–35 行 | 低 | 更新静态契约与资源归属 |
| `tests/test_direct_bridge.py` | 修改 | 5–15 行 | 低 | bundle 中包含插件身份/adapter |
| `docs/PLUGIN_DEVELOPMENT.md` | 修改 | 15–30 行 | 低 | 内置 Shell adapter 规则与 Daily 示例 |
| `public/bridge/main.html`, `main.js.gz` | 生成 | 构建产物 | 中 | 通过既有构建脚本刷新 |

预计手写生产代码约 160–295 行，测试约 220–400 行；实际以最小实现为准，不为达到估算而扩写。

## 3. 依赖关系

```text
Batch 1 Manifest/注册
  -> Batch 2 Shell adapter/贡献驱动接入
     -> Batch 3 controller dispose/启停/卸载验证
        -> Batch 4 Direct Bridge 重建与资源测试
           -> Batch 5 全量回归、发布检查、ZIP/SHA-256
```

Batch 2 依赖稳定的 panel ID；Batch 3 依赖 adapter 能触发停用；Batch 4 必须在 JS 入口稳定后重建，避免重复生成二进制资源；Batch 5 只在所有定向测试通过后执行。

## 4. 时间与额度评估

以下是工程执行时间估算，不由额度百分比换算：

| 工作 | 性质 | 预计时间 |
|---|---|---:|
| Manifest、组合根、Python 生命周期测试 | 高确定性 | 0.5–1 小时 |
| Shell adapter 与 main 接入 | 高确定性 | 1–1.5 小时 |
| dispose、取消及异步竞态测试 | 可能反复调试 | 1.5–3 小时 |
| Direct Bridge 重建与静态验证 | 中等确定性；受本机 esbuild 环境影响 | 0.5–1.5 小时 |
| 完整回归、文档、ZIP 和校验值 | 中等确定性；受完整测试耗时影响 | 1–2 小时 |

总执行时间估算：4.5–9 小时的常规工程工作量。该数字不是模型运行时间承诺。

Codex 消耗估算：确定性改动约需 20–35 次文件/测试工具调用和一轮中等上下文；竞态、bridge 构建或完整回归若失败，可能追加 10–25 次调用。预计属于一个中大型连续任务，而非一次短修改。当前会话无法读取 ChatGPT Codex 使用情况页面、剩余额度百分比或重置时间，因此不能诚实确认“当前额度一定足够”。本计划通过五个完整检查点控制风险；如果产品侧额度中断，最近一个通过测试的 Batch 即为可续接状态。

## 5. 分批交付

### Batch 1：Manifest 与注册

- 目标：Daily 获得唯一插件身份、panel contribution 和标准 Runtime 生命周期。
- 文件：新增 `weavien/product_plugins/daily_workbench.py`；修改 `app.py`；新增 Python 测试。
- 完成标准：可 install/activate/deactivate/reactivate/dispose；组合根默认激活；user toggle 可持久控制。
- 测试：新插件单元测试、应用组合测试、现有插件架构测试。
- 回退：删除新 factory 和组合根单一注册项；不涉及数据迁移。

### Batch 2：Panel Contribution 与 Shell 接入

- 目标：Shell 只在 `daily.workbench` contribution 存在时创建 Daily controller。
- 文件：新增 `js/plugins/daily_workbench_plugin.js`；修改 `js/main.js`；新增 adapter Node 测试；更新静态契约测试。
- 完成标准：启用创建一次、重复快照不重复绑定、停用隐藏并销毁、重启用重新创建；按钮可见性同步。
- 测试：adapter Node 测试、Daily contract、现有 Daily 行为测试。
- 回退：恢复 `main.js` 的直接 setup 调用并删除 adapter；Python plugin 可独立回退。

### Batch 3：dispose、停用和卸载闭环

- 目标：controller 提供幂等清理，停用/卸载不遗留静态 listener 或 AI stream。
- 文件：修改 `js/daily/daily_workbench.js` 和 Node harness/tests。
- 完成标准：dispose 可重复调用；静态监听解绑；活动简报取消；晚到异步结果不再更新已停用 UI；重新启用无双重事件。
- 测试：dispose、取消、晚到响应、重新绑定定向测试；Python runtime dispose 测试。
- 回退：回退 controller 改动和 adapter dispose 调用；不改变持久 Daily state。

### Batch 4：Direct Bridge 与资源

- 目标：刷新直接桥接 bundle，并证明 HTTP/Direct 两种 Shell 都消费同一插件贡献逻辑。
- 文件：生成 `public/bridge/main.html`、`public/bridge/main.js.gz`；修改 Direct Bridge/资源契约测试。
- 完成标准：构建脚本成功；bundle 无外部 JS/CSS；包含 Daily plugin ID、adapter 和现有 Daily UI；压缩资源可读取。
- 测试：`tests/test_direct_bridge.py`、direct bridge Node client、release resource tests。
- 回退：恢复两项生成文件及对应测试；源模块仍可在 HTTP 模式工作。

### Batch 5：完整回归与发布物

- 目标：完成文档、完整自动化回归、打包静态检查、扁平源码 ZIP 和 SHA-256。
- 文件：更新 `docs/PLUGIN_DEVELOPMENT.md`、实施报告/CHANGELOG；新增最终 ZIP（仓库外层交付目录）。
- 完成标准：分别报告完整 Python 与 Node 结果、失败/跳过项；ZIP 可列出且 SHA-256 可复算。
- 测试：全量 pytest、全部 `.test.cjs`、bridge/bundle verifier；条件允许时执行 Windows build 脚本的非 GUI 部分。
- 回退：文档与发布物可独立删除；源代码保持 Batch 4 已测试状态。

## 6. Windows 风险

- pywebview/WebView2 的 GUI 生命周期无法由 headless 测试替代，最终仍需人工启停和窗口关闭验证。
- Direct Bridge 使用压缩 IIFE 和 `eval` 启动；必须重建而不能只修改源 JS。
- 活动 AI 请求在 WebView 关闭/插件停用时存在晚到事件风险，需通过 request ID、listener 解绑和 disposed guard 共同处理。
- `:has()` 布局、固定 overlay 和 header trigger 保持原 HTML/CSS，避免插件化意外改变布局。
- PyInstaller 收集整棵资源树，但生成 bundle 可能陈旧；测试必须比较当前 marker，而不能只检查文件存在。
- 本次不宣称 Windows GUI 验收通过。

