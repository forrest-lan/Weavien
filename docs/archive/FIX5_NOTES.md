# Cleanup 12 Fix 5 — Word 图片和导出默认名称

- 修复公文 Word 导出 `_runs_official()` 忽略行内 Markdown 图片节点的问题；图片和图注现在正常写入 DOCX。
- 修复默认导出名称：已保存的 `.md/.markdown` 文档以源文件名作为 HTML、PDF、DOCX 保存对话框默认名称；未保存文档采用编辑器已有的文件名候选。
- 保留 Fix 4 的编辑器图片说明布局及 Fix 3 HTML/PDF 资源嵌入逻辑。
- 自动回归：公文 DOCX `word/media/image*.png` 和中文源文件名进入保存对话框测试通过。
- 仍需用户在 Windows GUI 上手动验收。未声称网络/动态渲染图片 DOCX 全覆盖。
