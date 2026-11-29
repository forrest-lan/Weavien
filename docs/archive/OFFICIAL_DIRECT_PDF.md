# 公文分页预览 — 直接 PDF（候选实现）

- Markdown Source → 已有结构块 `build_blocks` → ReportLab PDF → WebView 内只读 PDF。
- 不调用 Word/WPS、PowerShell、LibreOffice，也不使用旧 HTML 估算分页。
- 需要 `reportlab>=4,<5` 这个 Python 库；源码方式首次使用前运行 `python -m pip install "reportlab>=4,<5"`。如果打包 exe，需要把该库打包进去。
- 与 DOCX 共用 `services/export/official_layout.json` 页尺寸、边距、字号、行距和同一个结构块，但两个渲染器不同，无法保证逐行或逐页完全一致。
- 为不依赖电脑预装中文字库，当前 PDF 使用 ReportLab 内置的 `STSong-Light` 字体，**不等同于国标要求的仿宋/黑体/楷体**。这是一版可靠分页原型，不可宣称严格符合 GB/T 9704。
- 复杂表格、图片、数学和附件等块仍需进一步专项验收。普通 Markdown 打印不受影响。
- 用户电脑无需安装 Office；不存在对外部在线服务的依赖。
