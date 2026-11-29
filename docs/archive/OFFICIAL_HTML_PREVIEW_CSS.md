# 公文预览 CSS 独立化

- 新增 `css/official_preview_page.css`，所有规则限制在 `.official-preview-panel .official-html-mode`，不影响编辑器、普通 Markdown、Word 导出。
- 复用现有 JS 公文 HTML 分页器。Word 转 PDF 成功时仍使用 Word PDF；如果 Word COM 自动化失败，改用 HTML/CSS 专用排版预览，保留“查看原始 PDF”切换按钮。
- HTML 模式 A4/页边距/16pt/28pt 行距沿用 `official_layout.generated.css`；标题 22pt 宋体加粗、一级标题黑体、二级标题楷体，对应现有 DOCX 模板。
- 第一条非空文本作标题，转换仅在预览视图进行，不更改 Markdown 源码。
- **注意** HTML CSS 不等于 Word 排版引擎：字体度量、分页、复杂表格、落款判断可能不同，界面明确标为 HTML 预览。正式输出以 DOCX 为准。
- 保留 PDF 预览后端；没有更改公文校核、Workspace、导出功能及插件注册。

测试：`python -m unittest discover -s tests -q` 运行 87 项，1 项跳过，0 项失败；JS `node --check` 通过。Windows GUI 待验证。
