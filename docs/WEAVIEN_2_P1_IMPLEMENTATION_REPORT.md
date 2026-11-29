# Weavien 2.0 P1 连续实施记录

日期：2026-11-05

## Batch 1：Manifest 与注册

状态：完成。

变更：

- 新增 `weavien.product_plugins.daily_workbench`，插件 ID 为 `weavien.daily-workbench`，声明 `daily.workbench` panel。
- 复用现有 `PluginManifest`、`PluginContributions`、`PluginRuntime` 和 user toggle；未增加 Manager。
- 在 `app.build_application()` 的既有 `plugin_specs` 中安装并按保存偏好激活。
- 增加安装、激活、停用、重新激活、用户启停、descriptor 分离副本、dispose 和组合根测试。

测试：

```text
python -m pytest -q tests/test_daily_workbench_plugin.py tests/test_application_composition.py tests/test_architecture11.py tests/test_plugin_contract_cleanup.py
15 passed in 0.73s
```

检查点文件：

- 新增：`weavien/product_plugins/daily_workbench.py`
- 新增：`tests/test_daily_workbench_plugin.py`
- 修改：`app.py`
- 修改：`tests/test_application_composition.py`

回退：删除两个新增文件，并撤销 `app.py` 的 import、factory 和 `plugin_specs` 项，以及组合测试中的两条 Daily 断言。无数据格式迁移；现有 Daily Shell 仍保持原直接初始化行为。

## Batch 2–3：Shell contribution、启停与 dispose

状态：完成。为避免 contribution 已可停用而 listener 尚未清理的半成品，原计划两批合并为一个原子检查点。

变更：

- 新增可信内置 Shell adapter，只把 owner/module 均匹配的 `daily.workbench` 映射到已打包 controller；没有任意 JS loader。
- `js/main.js` 删除 Daily 的无条件直接初始化，在既有 contribution watcher 中同步启停，并在 `pagehide` dispose。
- Daily controller 增加幂等 `dispose()`、静态 DOM listener 追踪、AI stream 解绑、活动请求取消以及异步晚到结果失效。
- 保留原 HTML、CSS、状态 key、知识检索、DocumentProtocol、Editor 打开/定位及 AI service 调用。

测试：

```text
node --check js/plugins/daily_workbench_plugin.js
node --check js/daily/daily_workbench.js
node --check js/main.js
node --test tests/daily_workbench_plugin.test.cjs tests/daily_workbench.test.cjs
22 passed, 0 failed

python -m pytest -q tests/test_daily_workbench_contract.py tests/test_daily_workbench_plugin.py tests/test_application_composition.py tests/test_architecture11.py
19 passed in 0.82s
```

验证内容包括：重复 contribution 不重复创建、伪造 owner/descriptor 被拒绝、停用 dispose、重新启用、最终 dispose 幂等、固定 listener 解绑、活动 AI 请求取消和插件卸载。

检查点文件：

- 新增：`js/plugins/daily_workbench_plugin.js`
- 新增：`tests/daily_workbench_plugin.test.cjs`
- 修改：`js/main.js`
- 修改：`js/daily/daily_workbench.js`
- 修改：`tests/daily_workbench.test.cjs`
- 修改：`tests/test_daily_workbench_contract.py`

回退：撤销上述文件；恢复 `js/main.js` 对 `setupDailyWorkbench` 的直接 import/调用。Daily 持久状态格式未变化，无需迁移或删除用户数据。

## Batch 4：Direct Bridge 与资源

状态：完成。

构建：

- 首次执行 `node tools/build_bridge_assets.cjs` 真实失败：本机缺少 `esbuild`。
- 经用户授权使用 `npm.cmd install --no-save esbuild` 安装临时构建依赖，版本 `0.28.2`；`node_modules/` 已由 `.gitignore` 排除。
- 再次执行既有构建脚本成功：`main.html 132287 bytes`、`templates.html 30317 bytes`。
- 生成的 `public/bridge/main.js.gz` 解压后包含 `weavien.daily-workbench`、`daily.workbench` 和 `dailyWorkbench`；解压代码为 3,917,071 bytes。

测试：

```text
python -m pytest -q tests/test_direct_bridge.py tests/test_release_bundle.py tests/test_daily_workbench_contract.py
29 passed in 15.26s

node --test tests/direct_bridge_client.test.cjs tests/daily_workbench_plugin.test.cjs tests/daily_workbench.test.cjs
23 passed, 0 failed
```

检查点文件：

- 生成：`public/bridge/main.html`
- 生成：`public/bridge/main.js.gz`
- 构建脚本同时刷新但内容未必变化：`public/bridge/templates.html`、`public/bridge/templates.js.gz`
- 修改：`tests/test_direct_bridge.py`

回退：恢复四项 `public/bridge` 生成资源和 Direct Bridge marker 断言。临时 `node_modules/` 可删除且不属于源码交付物。

## Batch 5：完整回归、文档与发布物

状态：源码交付完成；Windows 二进制构建因环境依赖缺失未执行。

文档：

- 更新 `docs/PLUGIN_DEVELOPMENT.md`，记录内置 Shell adapter 的固定 ID 映射、生命周期和安全边界。
- 更新 `docs/CHANGELOG.md`，记录 P1 行为和未改变的核心边界。

完整测试：

```text
python -m pytest -q
280 passed, 3 skipped, 1 failed, 57 subtests passed in 43.12s
```

唯一失败：`tests/test_note_capsule.py::test_capsule_does_not_follow_existing_symlink` 在创建测试 symlink 时触发 Windows `WinError 1314`（当前账户没有符号链接权限），测试尚未进入被测业务代码，与 Daily 改动无关。

排除该环境用例后重跑：

```text
python -m pytest -q -k "not capsule_does_not_follow_existing_symlink"
280 passed, 3 skipped, 1 deselected, 57 subtests passed in 360.35s
```

完整 Node 回归：

```text
node --test <tests 下全部 15 个 *.test.cjs>
51 passed, 0 failed
```

Windows build preflight：

```text
python -c "import send2trash,struct,PyInstaller,webview,docx,reportlab,cairosvg,markitdown; from llama_cpp import Llama"
ModuleNotFoundError: No module named 'cairosvg'
```

因此没有运行 PyInstaller、`verify_windows_bundle.py dist/Weavien` 或 Windows 可执行程序；不能报告 Windows bundle 或 GUI 通过。Direct Bridge 源码资源构建已在 Batch 4 成功。

源码发布物使用既有 `tools/package_source_release.py` 生成，ZIP 为扁平根目录结构。完整性检查通过，包含 1,182 个文件；确认包含 P1 Python/JS 插件、当前 Direct Bridge 和实施报告，并排除 `knowledge`、`node_modules`、`.git`、`release`、缓存、数据库、模型和私有配置。最终 SHA-256 以 ZIP 生成后的外部校验结果为准。

## P1 最终状态

- 安装：组合根通过现有 `install_many()` 安装 `weavien.daily-workbench`。
- 启用：Runtime 激活后发布 `daily.workbench`，Shell adapter 创建现有 controller。
- 停用：`set_user_enabled(..., False)` 撤销 contribution；Shell dispose controller、隐藏入口并清理请求/listener。
- 重新启用：Runtime 恢复 contribution；Shell 创建新的 controller，不复用已撤销实例。
- 卸载：`PluginRuntime.dispose()` 撤销 contribution 并将插件状态置为 `disposed`；单元测试验证不可再次激活。
- 用户数据：`dailyWorkbench` setting schema 和现有内容不变，停用/卸载不删除计划或任务显示偏好。
- 核心边界：CM6、Markdown Source、DocumentContext、Revision、Proposal、Workspace mutation、知识索引和 Agent 均未修改。

## Python Worker 下一阶段接口准备

P1 没有实现 Worker。现有可复用准备包括统一 plugin ID/Manifest/permissions/lifecycle、contribution owner、cleanup/dispose 和 Shell generation 快照。仍缺少并应在 P2 单独设计的部分是 Manifest executor/entry 声明、独立进程握手、受控 IPC、请求 ID/取消/超时、崩溃回收和 capability RPC。P1 没有为了未来 Worker 提前改变核心接口。




