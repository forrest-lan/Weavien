# 公文文档类型插件抽离（第一阶段）

- 新增 `weavien/product_plugins/official_document.py`，通过既有 PluginRuntime 注册 `document-type.official` 服务贡献；未新增插件管理器。
- 应用组装阶段从 PluginRuntime 读取贡献，注入现有 `OfficeExportService`；DOCX 与 PDF 预览使用同一份第一非空行标题转换规则。
- 保留 `services/export/official_title.py` 的纯转换函数及现有 DOCX/PDF 渲染器；不更改 Markdown 原文或 CodeMirror。
- 原有 `weavien.official-review` 校核插件保持独立，后续可在稳定后合并为同一个公文产品插件。
- 本次不改变前端公文菜单、模板 UI 或版式参数。公文类型尚未做用户可切换的通用 documentType 选择器。
- 验证：117 passed, 1 skipped, 57 subtests passed。仍需 Windows 上对比 PDF 分页预览与 Word/WPS 导出。
