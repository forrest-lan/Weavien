# 公文插件整合第三阶段（保持功能）

- `official-document` 插件现在持有唯一的 `layout.json` 和 `official_standard.docx`。
- `services/export/official_layout.py` 作为兼容层继续提供 `LAYOUT` 和 CSS 合同函数。
- DOCX 导出器继续使用原有渲染流程，仅从公文插件资源访问器获取模板路径。
- PluginRuntime 中 `document-type.official` 的贡献描述包含模板路径、版式配置及预览 CSS URL。
- HTML/CSS 公文预览、PDF、校核和 Workspace 行为不作重写。
- 包含上一轮主送单位段落顶格修复。
- PyInstaller spec 显式打包插件自有 JSON 和 DOCX 模板。
- 回归：122 passed, 1 skipped, 57 subtests passed；DOCX 生成烟测通过。
- Windows GUI/打包后的路径仍需实机验证。
