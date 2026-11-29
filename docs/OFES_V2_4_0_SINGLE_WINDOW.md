# Weavien 2.4.0 — 单窗口与 Direct Bridge 报告

## 1. 结论

- 普通启动只创建一个 Weavien 主窗口（`app.py:run_pywebview` 是唯一 `webview.create_window`）。
- OFES 入口在**同一窗口**内显示/隐藏 `#ofes-workspace` View Host，不创建第二个窗口、
  不打开浏览器、不增加文档 Tab、不重建 CM6。
- 模板编辑器与每日模板管理器仍为按需辅助窗口，与 OFES 无关，未被删除。
- Direct Bridge 产物与源码标记、菜单、元素 ID、版本号一致。

## 2. 源码事实

| 检查 | 结果 |
|------|------|
| `webview.create_window` 出现次数（全仓库 Python） | 1（`app.py`） |
| OFES 子窗口模块 `hosts/ofes_observer_window.py` | 不存在 |
| `RuntimeBridge`/`NativeShellAPI` 的 `open_ofes_observer_window` | 不存在 |
| `js/main.js` 的 `window.open(` | 0 |
| `index.html` 同时包含 `#editor-workspace` 与 `#ofes-workspace` | 是 |

## 3. 启动级测试（本轮真实执行）

`tests/test_single_window_startup_v240.py` 用录制型 pywebview 双重替换替换传输层，
执行真实 `app.main()` / `app.run_pywebview()`：

- HTTP 启动：`create_window` 恰好 1 次；标题 `Weavien v2.4.0`；未调用 `webbrowser.open`；
  调用 `ofes_presentation` 后窗口数仍为 1。
- Bridge 启动（`--transport bridge`）：内联 `main.html`，1 个窗口，
  `http_server=False`，产物内含 `__WEAVIEN_DIRECT_BRIDGE__=true` 与 OFES 入口。
- 辅助窗口：启动阶段未创建模板编辑/每日模板窗口。

`tests/ofes_overlay_state.test.mjs` 用真实 `js/ofes/ofes_workspace.js` + 最小 DOM 验证：

- 打开只切换 `root.hidden` 与 body class，编辑器 DOM 节点身份和未保存文本不变；
- 按钮关闭、Esc 关闭都只恢复 hidden；
- 重复打开只刷新 Python presentation，不重建编辑器；
- Runtime 不可用时只更新状态文本，不显示也不创建界面。

## 4. Direct Bridge 一致性

`tools/verify_bridge_assets.py`（本轮通过，退出码 0）验证：

- `index.html` 的元素 ID ⊆ `public/bridge/main.html`；
- 菜单集合 `file/edit/format/official/help` 一致；
- 无外部入口 script/stylesheet；
- `main.html` 含 bootstrap 标记，gzip 可解压，大小 < 1 MB；
- 版本号 2.4.0 出现在标题与主 bundle；
- 必需行为标记存在（`ofes-workspace-open`、`open-ofes-observer`、
  `ofes_collaboration_start/status`、`knowledge.remove_source`、`notes.reindex`）；
- 禁止标记不存在（`open_ofes_observer_window`、`OFESObserverWindow`）。

产物摘要（`--json` 输出的一部分）：

| 文件 | 字节 | SHA-256 |
|------|------|---------|
| main.html | 142970 | dd185062…8dec8a |
| main.js.gz | 1172330 | 7cb781a0…195ead |
| templates.html | 27154 | 88021400…051d4 |
| templates.js.gz | 2615 | 69e4c0f7…36b4c |

### 构建说明（重要）

`tools/build_bridge_assets.cjs` 需要 `esbuild`。本环境 npm 安装因受限令牌在
`child_process.spawn` 处返回 EPERM，无法运行官方打包器。本轮**没有修改任何前端 JS
逻辑**，仅把 2.3.3 版本标签同步为 2.4.0（`main.html` 与 `main.js.gz` 内的
`BUILD_LABEL` 字符串），并用上述校验器做等价性检查。若后续修改 `index.html`、
`template-editor.html` 或 `js/**`，必须在有 esbuild 的机器上重新执行：

```
node tools/build_bridge_assets.cjs
python tools/verify_bridge_assets.py
```

## 5. Windows GUI 实测状态

**未能在本环境实测。** 真实启动 `python app.py --no-debug` 时，pythonnet 在
受限令牌下无法 `OpenProcess`，pywebview 抛出：

```
RuntimeError: Failed to initialize Python.Runtime.dll
System.ComponentModel.Win32Exception: 拒绝访问。
```

因此本报告不声称 GUI 通过。已提供可直接运行的验收脚本：

```
python tools/verify_single_window_gui.py --transport http
python tools/verify_single_window_gui.py --transport bridge
```

脚本会：枚举真实进程顶层窗口 → 通过 WebView2 远程调试端口点击 OFES →
再次计数窗口并断言 `#editor-workspace` 探针、CM6 探针、文本、Tab 数、滚动位置不变 →
点击关闭复验。环境不可用时退出码 3 并输出进程错误尾部，绝不伪装成功。
