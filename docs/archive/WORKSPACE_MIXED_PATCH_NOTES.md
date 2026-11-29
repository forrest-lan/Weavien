# Weavien Preview 3 · Workspace 混合文档与当前目录补丁

基于 Preview3 Writing First + 递归扫描补丁 + AI workflow 整理补丁 + Markdown 手册补丁。

## 变化
- Workspace 递归列出 `.md`、`.markdown`、`.txt`、`.docx`、`.docm`、`.pdf`。
- 新增「当前目录」按钮：仅在当前标签存在已保存且实际存在的文件时，将该文件所在目录设为工作空间；不复制或移动文件，不自动改动已有 Workspace。
- Word/PDF 项目点击后复用既有 Word/PDF 导入插件及 MarkItDown，转换为**未保存**的 Markdown 笔记；原始 Word/PDF 不会覆盖。
- Word/PDF 作为只读导入来源，不开放 Markdown 文件的重命名/删除菜单操作。
- 所有文件均显示子文件夹相对路径，避免同名文件混淆。

## 安装
将 ZIP 内文件按相对路径覆盖当前 Preview 3 源码目录，建议先备份。不要直接替换整个工程。

## 测试
- `python -m unittest discover -s tests -q`: 83 passed, 1 skipped（当前工作目录可发现的测试；不是完整 Windows GUI 验收）。
- JS `node --check` 与 Python 编译检查通过。

## 注意
- 原生 `.doc` / `.wps` 仍不支持直接转换，请先转成 DOCX。
- PDF 以文字为主；扫描版图片 PDF 不保证得到可用文字，取决于现有 MarkItDown 实现。
- 本次是工作空间列表与“打开/导入”，尚未把多文件的内容批量送入 AI。后续跨文档 AI 应由用户选择材料、按需转换和抽取，并保留文件来源。
- 当前 Workspace 最多展示 200 个文件；不遍历目录链接、隐藏文件夹和常见缓存目录。
