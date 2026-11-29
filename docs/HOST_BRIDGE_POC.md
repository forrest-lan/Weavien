# 宿主桥接说明（当前基线 PoC5）

2026-10-30，用户确认今天整理的完整源码作为新的 Weavien 基线。本版保留两种传输方式：默认启动仍使用 HTTP；宿主桥接可通过单独启动入口选择。本文记录桥接实现与 Windows 验收范围，不代表已完成所有发行验收。

## 启动

用当前能运行 Weavien 的 Python 环境，双击 `启动-Weavien-Bridge.bat`，或运行：

```powershell
python app.py --transport bridge --no-debug
```

控制台应显示 `Direct host bridge: HTTP servers disabled`。

普通 `python app.py` / `启动-Weavien.bat` 仍走 HTTP 路径。bridge 模式不能与 `--browser` 同时使用；缺少 pywebview 时直接报错，不悄悄切回 HTTP。

## 验证路径

- 文档请求从 fetch /api/invoke 改走 pywebview.api.protocol_invoke，保留 DocumentProtocolAPI 的方法清单与串行执行。
- 工作空间、设置、AI 等沿用现有 NativeShellAPI / RuntimeBridge。
- 主窗口和模板窗口都使用内存 HTML，url=None，webview.start(http_server=False)。不创建 RuntimeServer，也不让 pywebview 将本地文件路径自动变为静态 HTTP 服务。
- UI 脚本预打包并压缩，经只读、限定名称的 read_ui_bundle 桥接读取，在页面内解压执行。帮助文档也使用固定清单读取。
- 本地图片继续遵守原文档目录边界，以临时 data URI 用于展示；不会把 data URI 写回 Markdown。远程图片的原有 HTTP/HTTPS 引用仍保持原行为；“无本地服务器”不代表禁止用户主动访问网络。
- Mermaid 使用与原资源相同的 11.12.2 版本官方单文件构建，避免原第三方 chunk 图的动态预加载依赖。许可证在 public/bridge/vendor。CM6、KaTeX 与文档内容规则保持原有实现。
- 主界面 HTML 约 108 KB，模板 HTML 约 27 KB，避免 WebView2 NavigateToString 的 2 MB 限制。

## 已做的检查

1. Python：直接协议转发、启动时禁止构造 HTTP 服务、主/模板内存 HTML、帮助读取清单、图片目录边界及资源大小限制。
2. JS：禁用 fetch 时仍可连接和调用文档协议；原模板与文件树检查。
3. 真正 Chromium 页面 + Python 服务对象（通过测试绑定模拟 pywebview.api，不启动 HTTP）：打开 Markdown、CM6 输入、Ctrl+S 写回磁盘、本地图片、KaTeX、Mermaid、独立模板页面保存；两个页面均未发出 HTTP 请求。

浏览器验证不等于 Windows 原生 pywebview 验收。仍需在你的 Windows 环境验证 pywebviewready、真实 JS/Python 桥接、大资源返回、原生窗口和关闭流程。

## 最少 Windows 实测

1. 从本目录运行 bridge 启动 BAT，确认控制台说明传输模式，界面正常出现。
2. 打开、修改、保存一篇文档，再检查磁盘内容；切换标签并检查未保存状态。
3. 打开包含相对图片、公式、Mermaid 的短文档；打开两本帮助手册。
4. AI → 提示词模板，确认独立窗口加载、编辑、保存和关闭正常。
5. 加载已有 GGUF，试一次生成与停止；本环境没有你的模型，未实测本地推理。

可在 PowerShell 用下面命令查看主 Python 进程是否存在监听端口（填写实际进程 ID）：

```powershell
Get-NetTCPConnection -State Listen -OwningProcess 你的进程ID -ErrorAction SilentlyContinue
```

本版启动 BAT 不开启远程调试端口；也不会在 bridge 模式读取 WEAVIEN_DIAGNOSTIC_PORT 来开启调试监听。浏览器自身的其他进程或你显式配置的外部工具不在此结论范围内。

## 开发者重新生成 UI

只运行本包不需要 Node/npm。修改 JS、CSS、index.html 或模板页面后，要重建预打包资源，否则 bridge 模式仍使用旧快照：

```sh
npm install --no-save esbuild
node tools/build_bridge_assets.cjs
```

原 HTTP 模式直接读取源码文件，不受这一要求影响。生成器使用已随包提供的 Mermaid 单文件，不会下载依赖资源。生成后的 public/bridge/main.html、templates.html、main.js.gz、templates.js.gz 都需要保留；现有 spec 的 public 目录收集规则已涵盖它们。

## 限制与决策

宿主桥接是当前源码基线的一部分，但默认传输仍为 HTTP。当前文档没有提供启动时间、内存、包体或输入延迟的基准测试数据；不要据此宣称性能提升。是否将桥接设为默认或移除 HTTP 路径，留待后续 Windows 实测与明确决策。

参考：
- https://pywebview.flowrl.com/guide/architecture
- https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/working-with-local-content
