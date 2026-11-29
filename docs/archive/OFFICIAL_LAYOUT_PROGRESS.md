# 公文同源版式第一轮（候选）

- 从 `services/export/official_layout.json` 读取 DOCX 的页面与正文尺寸，生成 `css/official_layout.generated.css` 供预览使用。
- DOCX 官方样式正文：仿宋 16pt、固定 28pt 行距、首行 2 字；各级标题不继承首行缩进。
- HTML 公文预览不再按 `blockCost` 猜测页数，按实际 DOM 高度将完整块移动到下一页。
- 单个长段落如果超过整页正文高，标出跨页警告；尚未实现行级拆分，不能宣称和 Word 完全分页一致。
- Python 全量测试 100 passed, 1 skipped, 37 subtests passed。未进行 Windows Word/WPS GUI 对照。

后续要真正所见即所得：让同一份结构模型同时进入 DOCX 输出与可用的 DOCX/PDF 渲染预览，并执行实际分页对照验收。当前 HTML 预览仅改善一致性，不等于 DOCX 原生渲染。
