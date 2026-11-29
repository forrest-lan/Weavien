# Weavien 2.0 — Public Preview

**A local-first Markdown editor and AI-powered personal knowledge workspace for Windows.**

Weavien 是一个以 Markdown 为核心、集工作空间、本地知识管理、文档导入与 AI 协作为一体的 Windows 桌面工作台。

[English](README.md) · [代码地图](docs/START_HERE.md) · [构建说明](docs/WINDOWS_BUILD.md)
[官方网站](https://forrest-lan.github.io/Weavien-Public-Homepage-flat/) · [Windows x64 下载](https://github.com/forrest-lan/Weavien/releases/download/v2.0.0-preview.1/Weavien-2.0-Windows-x64-Slim-RC.zip) · [Release 说明与校验文件](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1)

**快速入口：** [完整用户手册](website/docs/USER_GUIDE.zh-CN.md) · [Markdown 语法说明](website/docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md) · [Quick Start](website/docs/QUICK_START.zh-CN.md)

## 主要功能

- Markdown 编辑、保存、多标签及带标题锚点的内部链接导航。
- Workspace 工作空间恢复与 Knowledge 本地知识索引/查询。
- 文档导入。
- AI 协作，写入前确认并支持撤销。
- 可选的本地 GGUF 推理；模型文件不包含在下载包中。

## Windows 安装运行

下载上方完整 x64 ZIP，解压全部文件，再运行解压目录中的 `Weavien/Weavien.exe`。请保留配套运行文件，不要只提取 EXE。校验和及发行说明见 [v2.0.0-preview.1 页面](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1)。

当前为 **Public Preview**：云端 API 实测因缺少凭据而 **BLOCKED**；干净 Windows 机器测试为 **NOT TESTED**；OFES 不属于本次发行范围。

## 当前状态

本仓库以 **Public Preview** 形式公开，使用受限的 Preview License，不是正式开源项目。已批准的 Slim-RC 在当前 Windows 机器通过本次范围内的 GUI 验收；干净 Windows 机器尚未测试，云端 API 因缺少真实凭据而阻塞。

支持 Markdown、多标签、Workspace、大纲、搜索、图片、公式、Mermaid、脑图、DOCX 导出及公文辅助。表格采用稳定的源码编辑方式。本地 AI 通过 llama-cpp-python 运行，模型独立，不需要另开 llama-server。

## 源码启动

完整解压到可写目录。建议使用 Python 3.11/3.12 x64，在虚拟环境安装所需依赖：

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install "pywebview>=6,<7" "python-docx>=1.1,<2" "reportlab>=4,<5" "Send2Trash>=1.8,<3"
python app.py
```

也可双击 `启动-Weavien.bat`；启动脚本会优先使用项目内 `.venv-build` 或 `.venv`，再回退到 PATH 中的 Python。浏览器模式使用 `python app.py --browser`。可选依赖见 requirements.txt；本地 AI 的 llama-cpp-python 请按本机环境安装，模型在设置中选择。配置模板为 config/ai.example.json，真实配置与知识库数据不纳入 Git。

## Windows 打包

运行 `build_windows.bat`；脚本会优先复用原项目内 `.venv-build`，然后是 `.venv`，否则使用 PATH 中的 Python。全新环境的完整依赖清单是 [requirements-build.txt](requirements-build.txt)。源码 ZIP 不包含虚拟环境；覆盖原项目源码时保留原 `.venv-build` 即可复用。完整步骤与环境选择顺序见 [Windows 构建指南](docs/WINDOWS_BUILD.md)。

## 许可

当前 LICENSE 仍为限制修改和分发的预览评估许可，尚不是开源许可。公开仓库仅表示 Public Preview 源码可见，不授予自由再分发或修改权。详见 docs/GITHUB_PREPARATION.md。

## 文件夹树候选版

本包合并源码模块漏打包修复与 Workspace 文件夹树。支持逐层展开、空目录、新建目录/文档、复制添加已有文件、改名、工作空间内移动和拖放、在系统文件管理器中显示、移入系统回收站。文件/目录改名和移动会同步已打开文档的路径，保留未保存状态。删除涉及打开文档时，请先保存并关闭相关标签页；回收站不可用时停止，不转永久删除。移动后不会自动重写正文中的相对图片/文档链接。详见 docs/WORKSPACE_TREE.md。

## 启动与宿主桥接

默认启动仍使用 HTTP 传输。无本地 HTTP 服务的宿主桥接包含在当前基线中，可用 `启动-Weavien-Bridge.bat` 或 `python app.py --transport bridge --no-debug` 启动。两种方式共用当前源码；桥接模式的 Windows 检查记录见 [HOST_BRIDGE_POC](docs/HOST_BRIDGE_POC.md)。

## OFES 研究代码（不属于本次 Windows 发行范围）

仓库保留 OFES 研究源码和研究入口。本次 Windows Public Preview 不包含 OFES 交付承诺；不表示 OFES 已完成或通过验收。


## 用户文档

- [完整用户手册](website/docs/USER_GUIDE.zh-CN.md)
- [Markdown 语法与 Weavien 特色标记](website/docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md)
- [快速上手](website/docs/QUICK_START.zh-CN.md)

## 发布状态

应用运行时版本标识为 2.0。Windows 包是 **Public Preview 预发布版**，不是稳定版或正式开源发行。仓库保留受限的 Preview License；本 README 不授予开源再分发或修改权限。首选 90.31 MiB Slim-RC 已发布为 [v2.0.0-preview.1 Pre-release](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1)。
