# 公文分页预览：与 DOCX 排版统一（本轮）

## 问题根因
之前的“PDF 只读预览”由 ReportLab 单独生成，使用 STSong-Light 便携字体，且没有完整复刻 DOCX 模板的公文标题、正文层级、落款、字号与字体。因此 Word 导出正确但 PDF 预览效果不同。

## 修改
- 保留完整公文插件结构与原 DOCX、PDF 实现；仅改变预览优先路径。
- Windows 且装有 Microsoft Word：从公文插件生成的**同一套 blocks**调用 `render_docx(style='official')` 创建临时 DOCX，并由 Word 通过 COM 的 `ExportAsFixedFormat` 转为 PDF。临时文件在任务结束后清理。
- Word 不可用/未安装：自动回退原 ReportLab PDF（不改变之前的可用性），**界面明确标注“PDF 近似预览（未使用 Word 排版）”**，避免误以为同版。
- 不改变 Markdown 内容、不修改正式导出流程、不改变 Workspace 和文件存储。

## 注意
- 此处 Microsoft Word 是可选外部依赖；WPS 不作为相同效果的保证，未增加或假定 WPS COM 自动化接口。
- Word 可能首次启动/许可授权/安全配置阻止自动转 PDF；出现这种情况会回退便携预览。
- 确保打开时 Word 没有悬挂的授权对话框。
