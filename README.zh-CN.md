# Weavien

**当前版本：Weavien 2.0。** 日常 `python app.py` 启动提供 Markdown 写作、每日工作台、Workspace、Knowledge、AI 助手、插件与导出能力；OFES 研究能力保留独立入口。

本地优先的 Markdown 写作与知识工作空间，支持可选的本地 AI。

- Markdown 内部链接与标题锚点修饰键导航。

[English](README.md) · [代码地图](docs/START_HERE.md) · [构建说明](docs/WINDOWS_BUILD.md)
[GitHub Pages 主页部署](docs/GITHUB_PAGES.md)

## 当前状态

Windows GUI、用户私有 Workspace 与真实 GGUF 仍需在发布前完成实机验收。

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

当前 LICENSE 仍为限制修改和分发的预览评估许可，尚不是开源许可。公开称为开源前，需要作者选定并替换许可证。详见 docs/GITHUB_PREPARATION.md。

## 文件夹树候选版

本包合并源码模块漏打包修复与 Workspace 文件夹树。支持逐层展开、空目录、新建目录/文档、复制添加已有文件、改名、工作空间内移动和拖放、在系统文件管理器中显示、移入系统回收站。文件/目录改名和移动会同步已打开文档的路径，保留未保存状态。删除涉及打开文档时，请先保存并关闭相关标签页；回收站不可用时停止，不转永久删除。移动后不会自动重写正文中的相对图片/文档链接。详见 docs/WORKSPACE_TREE.md。

## 启动与宿主桥接

默认启动仍使用 HTTP 传输。无本地 HTTP 服务的宿主桥接包含在当前基线中，可用 `启动-Weavien-Bridge.bat` 或 `python app.py --transport bridge --no-debug` 启动。两种方式共用当前源码；桥接模式的 Windows 检查记录见 [HOST_BRIDGE_POC](docs/HOST_BRIDGE_POC.md)。

## OFES 2.2 自治工作台实验

在项目根目录运行 `python app.py --ofes-workbench`，打开真实资料检索、AI 证据分析与报告预览工作台。该入口使用当前 Weavien RAG、AIService 和文件服务；每条协作关系都需要用户授权，保存报告需要单独确认。`python app.py --ofes-lab` 仍用于底层持久自治测试。


### 2.2.1 原有 AI 链路接通

自治工作台直接读取 Weavien 原有 AIService 配置，可通过现有模型文件选择器配置 GGUF，并使用原有连接测试验证。工作台与编辑器共用同一个 AIService 实例，不新增模型管理或推理系统。干净源码包不携带用户私有配置；源码模式下需从工作台选择现有模型，打包安装模式继续使用 `%LOCALAPPDATA%/Weavien`。


## 用户文档

- [完整用户手册](website/docs/USER_GUIDE.zh-CN.md)
- [Markdown 语法与 Weavien 特色标记](website/docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md)
- [快速上手](website/docs/QUICK_START.zh-CN.md)

## 发布状态

应用运行时版本标识为 2.0。当前工作不代表正式公开发布。仓库保留受限的 Preview License；本 README 不授予开源再分发或修改权限。
