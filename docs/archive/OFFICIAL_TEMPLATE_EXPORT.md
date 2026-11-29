# 公文 DOCX 模板导出（发布候选）

- `services/export/templates/official_standard.docx` 是随源码交付的公文样式模板。
- `services/export/docx.py` 中 `style='official'` 加载模板；`comfortable` 不变。
- 结构识别不再将 Markdown 所有一级标题等同于公文主标题。依照可识别的中文编号处理公文标题层级，第一条非编号 Markdown 标题作为文档主标题。
- 公文导出不依赖 Word 内置 Heading 或 List Number 段落样式，不依赖用户 Normal 样式配置。
- 仅验证适用的页面与样式参数写入文档；这不是对所有 GB/T 9704—2012 构成要素的完整合规认证。对日期、落款、附件、页码等复杂结构仍需实测。
- 本机无 Microsoft Word/WPS；样例使用 LibreOffice 渲染检查，字体替代可能导致排版差异。
- 不影响普通 Markdown DOCX、普通打印、公文 PDF 预览、Tab 和编辑器。
