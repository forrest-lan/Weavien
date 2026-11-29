# Word/WPS 导入插件

## 当前范围

- 使用 Microsoft MarkItDown 解析 Word/WPS 导出的 `.docx` / `.docm`。
- 支持导入为新笔记，或直接导入知识库作为只读知识源。
- 解析标题、正文、基本粗体/斜体、列表和表格。
- 图片暂不提取，导入时会返回提示；原文件不会被修改。
- `.doc` / `.wps` 旧格式请先在 Word/WPS 中另存为 `.docx`。
- PDF 导入已通过 MarkItDown 的 PDF 转换能力接入；扫描件仍需要后续 OCR 能力。

## 边界

- 文件选择属于 HostRuntime。
- 转换服务只输出 Markdown，不创建文档。
- 导入为新笔记继续使用 DocumentProtocol `openTextNew`，不直接写 Source。
- 导入知识库通过 RagBridge 写入参考知识索引，不进入笔记索引。
- 转换服务位于 `services/importer/markitdown_importer.py`。
- 插件实现位于 `weavien/product_plugins/document_import.py`，前端入口位于 `js/plugins/word_import.js`。

## 命令

- `document.import.word(path)` / `document.import.pdf(path)` / `document.import.document(path)`：解析并返回 Markdown。
- `document.import.word_to_knowledge(path)` / `document.import.pdf_to_knowledge(path)`：解析后写入知识源索引。
