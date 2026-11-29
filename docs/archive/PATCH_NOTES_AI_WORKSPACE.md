# Weavien Preview 3 — AI 公文模板 + Workspace 子目录补丁

基线：`Weavien-Preview3-Writing-First-release-candidate-flat.zip`。

## 变更

- `services/ai/templates.py`：增加可编辑的内置公文写作模板：公文起草、公文扩写、公文续写、公文精简、公文提纲。原有快捷任务和上次验证的普通续写均保留。
- `runtime/files.py`：Workspace 文档发现支持递归列出子文件夹，仅接受 `.md/.markdown/.txt`，跳过符号链接、隐藏目录及常见依赖/缓存目录；修正子目录文件重命名、删除的作用范围与同目录重命名位置。
- `runtime/host.py`：仅显式打开 Workspace 时递归浏览；自由写作当前目录仍保持原来的单层扫描。
- `js/shell/workspace_files_panel.js`：子目录文件展示相对路径，便于区分同名文件。保持 200 文件展示上限和既有平铺列表交互。
- `tests/test_workspace_recursive_listing.py` 与 `tests/test_official_writing_templates.py`：新增回归测试。

## 使用

解压本补丁 ZIP，保持目录层级，将文件覆盖到已经解压的 Preview 3 程序源码目录。无需 `pip install -e .`。覆盖前备份原文件。原始发布 ZIP 不会被更改。

## 验证

`python -m unittest discover -s tests -p 'test_*.py' -q`：84 tests, 1 skipped（当前 Linux 环境），以及 `node --check js/shell/workspace_files_panel.js` 通过。仍需在 Windows GUI 中检查 Workspace 的文件展示及模板选择操作。

## 限制

- 当前是递归**平铺显示**，不是可展开/折叠的目录树；文件过多仍受 200 条限制。
- 公文模板默认提示词仅控制模型行为，无法严格保证模型输出；接受 AI 文本仍需要作者确认。
- 本轮没有修改已经工作的本地 GGUF 引擎和 RAG 设置，也没有改变普通续写任务。
