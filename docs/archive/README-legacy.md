# Weavien v0.7.0 Preview 2

**本地优先的 Markdown、文档审阅与 AI 辅助编辑器。** 这是供受邀测试者评估的预览候选版本，不是正式版，也不是 Windows 免安装 EXE。

> 开发者请先读 [代码地图（30 分钟理解架构 / 5 分钟定位代码）](docs/START_HERE.md)。
> 中文写作用户可在设置中启用 [中文 Markdown 快捷输入](docs/CHINESE_MARKDOWN_INPUT.md)，不修改 GFM 语法。

## Windows 快速启动（源码试用包）

1. 将 ZIP 完整解压到可写入的普通目录（例如 `D:\Apps\WeavienPreview`），不要直接在压缩包中运行。
2. 使用已经安装的 **64 位 Python**（包括 Conda 环境），并确保在命令行能够运行 `python`。只有找不到 `python` 时脚本才尝试 `py -3`。
3. 双击 **`启动-Weavien.bat`**。未安装 `pywebview` 时会通过默认浏览器打开本地界面；首次启动不需要网络。
4. 若希望使用独立桌面窗口与系统文件对话框，可在命令行执行 `python -m pip install "pywebview>=6,<7"` 后重新启动。
5. 若需要 DOCX 导出：`python -m pip install "python-docx>=1.1,<2"`。从源码运行时，本地 AI 需要自行安装 `llama-cpp-python` 并配置 GGUF 模型；Windows 发布脚本会打包 CPU 版 `llama-cpp-python` 推理运行时，但**不会打包 GGUF 模型**。

> 注意：浏览器模式的原生文件对话框、Office 调用等可能有限制；正式的普通用户发布方式应是在 Windows 构建并实测 `Weavien.exe`，参见 [Windows 构建说明](docs/WINDOWS_BUILD.md)。

构建独立 Windows 程序时，请激活已验证的 64 位 Python / Conda 环境后运行 `build_windows.bat`。脚本复用当前环境，不自动安装依赖。具体参见 [Windows 构建说明](docs/WINDOWS_BUILD.md)。历史变更统一见 [CHANGELOG](docs/CHANGELOG.md)。

## 主题设置更新（候选修补版）

- 「文件 → 设置 → 主题」支持 **浅色、色彩化、深色、跟随系统**，可设置强调色；保存到应用设置，重启保留。
- 主题颜色集中于 `css/themes.css`，切换逻辑由 `js/shell/theme_controller.js` 提供；参见 [主题契约](docs/THEMES.md)。
- 中央 Markdown 纸张、字体、行距、Source 和 CM6 交互不随界面主题改变。
- Windows GUI 主题视觉验收尚未完成，此包先作为 Preview 2 的主题候选修补版。

## Preview 2 稳定性清理（cleanup1）

- 应用设置（主题、侧栏等）统一通过原有 `SettingsStore` 保存：写入临时文件后原子替换；失败时恢复内存中的原配置且不发送误导性的变更事件。
- 没有更改 Markdown、编辑器内核、插件注册或标题/文件名规则。Windows GUI 仍需针对这份候选包确认。

## Preview 2 变化

- 参考 Idea Note 与 Markra 的外围界面，统一菜单、Tab、侧栏、插件面板和状态栏，**正文排版保持不变**。
- Markdown 继续默认核心；CodeMirror 已通过内置 Markdown EditorProvider 封装，动态第三方中央视图仍在规划。
- 增补 GFM 的裸链接、单双删除线、含管道符代码表格及导出语义。**尚未通过完整官方 GFM 规范套件**。

详见 [GFM 兼容范围](docs/GFM_COMPATIBILITY.md)、[Workbench 插件边界](docs/WORKBENCH_PLUGIN_BOUNDARIES.md)、[Preview 2 发行说明](docs/RELEASE_NOTES-Preview2.md)。

## 主要能力

- Markdown 源码编辑、多 Tab、工作区恢复、全文搜索和大纲导航。
- 本地图片、数学公式、离线 Mermaid、Mindmap 以及源码优先的表格编辑。
- 审阅与公文校核；Word/WPS 导出需要可选 Python 依赖；PDF 导出视系统浏览器支持情况而定。
- 本地 GGUF AI 辅助、流式输出、工具调用预览、文档版本校验、Proposal 确认后写入。
- 插件面板可关闭并从菜单重新打开；插件可停用和启用。

## 数据、隐私与限制

- 程序默认在本机启动回环地址上的临时 HTTP 服务；离线渲染资源随包提供。
- 源码运行模式将配置/工作区数据保存在解压目录，**请使用可写目录**，不要放入 `Program Files`；Windows EXE 模式的数据目录在 `%LOCALAPPDATA%\Weavien`。
- 未内置云模型、远程账号或 GGUF 权重。链接和本地文件等操作依用户选择，需自行核实敏感文档处理规定。
- 公文规则检查为辅助能力，不替代人工核对；Agent Tool Calling 仍属于预览功能。
- 本版本的 Windows GUI 只继承此前 RC2.4/RC2.5.2 的用户实测结果；**此发布包本身尚未做 Windows 安装/可执行文件的实机验收**。

## 更多信息

- [发布说明](docs/RELEASE_NOTES-Preview2.md) · [Cleanup 历史](docs/CHANGELOG.md)
- [Windows 本地构建](docs/WINDOWS_BUILD.md)
- [插件开发](docs/PLUGIN_DEVELOPMENT.md)
- [许可证](LICENSE)（评估许可，限制二次分发和商用）
- [第三方组件](THIRD_PARTY_NOTICES.md)

### 反馈问题

请提供系统版本、Python 版本、复现步骤与报错文本；**发日志前先删除本地路径和敏感文档内容**。

## Cleanup 2 · Shell 视觉语言收口

参考 Material 3 的色阶分隔理念，对外围菜单、侧栏、文档 Tab 和面板边界做轻量统一；深色 Shell Token 现在集中归 `themes.css` 管理。**正文排版、Markdown Source 和编辑交互不变。** 详见 [`docs/SHELL_VISUAL_LANGUAGE.md`](docs/SHELL_VISUAL_LANGUAGE.md)。

## Cleanup 3 · JS 重复实现整理

插件面板贡献校验、大纲标题投影读取已统一，移除了未使用的 AI 面板切换旧函数；**交互契约、CM6、自动编号、主题与正文未修改**。详见 [`docs/RELEASE_NOTES-Preview2.md`](docs/RELEASE_NOTES-Preview2.md)。

## Cleanup 4 · 文件菜单精简与演示插件退出默认启动

- 原生 `.md` 保存使用「保存/另存为」，不再在「导出」菜单重复提供 Markdown。
- 「文件 → 导出」统一收纳 HTML、Word 公文版式、Word 普通版式、PDF；「打印」保持独立。
- 删除「在 Word/WPS 中打开」菜单项，DOCX 文件仍可在 Word/WPS 手动打开。
- 演示文档统计插件不再随应用启动或出现在帮助菜单；教学示例代码保留供开发者参考。`document.statistics` 已由独立内置工具插件提供，Agent Tool API 不变。
- 本轮不修改 Source、Markdown/CM6、版式与导出服务。

## 架构收口 · Cleanup 5

不增加功能、不改内核。本轮将通用菜单弹层从 `js/main.js` 移到 `js/shell/menu_popup.js`，去掉无读取调用方的 `productCommands` 状态，菜单动作与插件贡献快照依然由原入口管理。源码入口与职责地图见 [`docs/START_HERE.md`](docs/START_HERE.md)。


## Cleanup 6 · 架构、接口与插件边界收口

本轮仅迁移纯声明式的内置 UI/Renderer 产品插件工厂：从 `app.py` 到 `weavien/product_plugins/surfaces.py`，保留 `app.build_surface_plugins` 兼容导出，全部插件 ID、权限与渲染器安装逻辑不变。

权威入口：[代码地图](docs/START_HERE.md)；[架构与插件机制审计](docs/ARCHITECTURE_AUDIT.md)。实际检查区分已实现产品插件、内置 Markdown Provider 与未来多视图插件目标。不存在工作区恢复重复调用，未经验证的猜测不作为清理理由。



### 图片导入（Image Asset Plugin）

在保存过的 Markdown 中使用「格式 → 插入本地图片…」，或直接在正文粘贴/拖入 PNG、JPEG、GIF、WebP 图片。未保存文档（包括空白欢迎页面拖入图片）会先提示保存，保存成功后自动插入；文件会以内容哈希存入文档目录的 `assets/`，正文插入标准相对引用。单图上限 12 MB。

注意：跨目录移动 Markdown 或“另存为”到其他目录时，请一并复制 `assets/` 素材目录；当前版本尚未自动随文档迁移素材。图片不会嵌入 `.md`。不支持 SVG 自动导入（可保留已有手写链接）。

## Cleanup 10.9 · pywebview file dialog deprecation

优先使用 `webview.FileDialog.OPEN/SAVE/FOLDER`，仅在旧版 pywebview 不提供新版枚举时回退到旧常量，避免现代版本因读取 `OPEN_DIALOG` 等弃用属性而打印警告。文件对话框行为未改变；仍需在 Windows GUI 中验证打开、另存为与选择目录。

## 支持项目

欢迎通过 [支持 Weavien 持续开发](docs/SUPPORT.md) 了解自愿赞助渠道。**收款二维码目前为占位图片，替换真实图片前尚不能收款。**

## Windows 构建：复用当前开发环境（默认）

如果当前 Conda/venv 环境中的 `llama-cpp-python` 已经正常工作，请先激活该环境，再运行 `build_windows.bat`。该脚本不创建虚拟环境、不安装依赖，也不限制 Python 小版本；它会先验证 `llama_cpp` 原生绑定、PyInstaller、pywebview 和 python-docx 能否导入，再执行打包。

```bat
conda activate YOUR_EXISTING_ENV
python -c "import sys; print(sys.executable); from llama_cpp import Llama; print('llama OK')"
build_windows.bat
```

若 `python` 不是目标解释器，可在当前终端指定完整路径：
```bat
set "WEAVIEN_BUILD_PYTHON=C:\\path\\to\\env\\python.exe"
build_windows.bat
```

注意：成功导入开发环境中的 llama.cpp 只能证明构建输入可用，不能替代发布产物的端到端验证。仍需在无 Python 的干净 Windows 环境中启动 EXE，实际加载 GGUF、生成/停止文本，并验证编辑与保存。


## 文档与维护

- [Cleanup 历史变更](docs/CHANGELOG.md)
- [Windows 构建指南](docs/WINDOWS_BUILD.md)
- [发布检查清单](docs/RELEASE_READINESS.md)
- [支持与反馈](docs/SUPPORT.md)
