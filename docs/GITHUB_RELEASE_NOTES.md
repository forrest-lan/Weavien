# Weavien v0.7.0 Preview 2 — Windows 公开预览版

Weavien 是一款本地优先的 Markdown 编辑器，支持数学公式、Mermaid、Mindmap、图片、多标签页以及可编辑的本地 AI 提示词模板，提供公文预览与导出辅助能力。

## 下载与运行

下载 `Weavien-v0.7.0-Preview2-Windows-x64.zip`，解压整个 `Weavien` 文件夹，双击 `Weavien.exe`。请勿单独移动 EXE。需 Windows x64 和可用的 WebView2 Runtime。

## 本地 AI

Windows 完整包内应包含 `llama-cpp-python` CPU 后端，但**不包含 GGUF 模型**。需要自行下载合法来源的兼容 GGUF 并在设置中选择模型路径。首次启动请先在设置中配置本地模型。

## 预览版已知限制

- 引用块内的数学公式已改善，但引用内列表、任务列表、围栏代码与表格的完整嵌套 Markdown 结构仍在完善中。
- 不保证所有 Markdown 扩展与外部编辑器完全一致。
- 部分高级操作、插件和 AI 效果依赖本地环境及模型。

## 反馈

请提交复现步骤、版本号、系统版本、非敏感错误日志及必要截图。请勿提交私人文档、模型或密钥。

## 发布校验

发布附件应包含 ZIP 和 SHA-256；安装方式、许可证与第三方声明请随包一并查看。

## 自愿支持开发

Weavien 核心功能免费，赞助完全自愿。如希望支持后续开发，请参阅仓库的 [支持项目页面](docs/SUPPORT.md)。**目前微信、支付宝图片仍是占位图，替换后才可收款。**


## Windows build note
The default `build_windows.bat` uses the currently activated 64-bit Windows Python environment. It does not install or replace `llama-cpp-python`. Test the packaged executable on a clean Windows machine with a GGUF model before publishing.
