# Weavien 2.0 用户文档

本目录包含 Weavien 中文用户文档：

- `docs/QUICK_START.zh-CN.md`：10 分钟快速上手。
- `docs/USER_GUIDE.zh-CN.md`：完整使用手册。
- `docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md`：Markdown 标准语法、Weavien 扩展标记与兼容性参考。

## 文档依据与版本说明

本轮依据可访问的 Weavien 源码归档及其 Markdown Parser、Presentation、Interaction、功能文档和回归样例编写。归档 README 标注稳定基线为 2.4.6，源码归档名称为 2.4.8 Source Governance。发布前应使用最终发布源码/安装包进行一次功能核对，尤其是菜单命名、快捷键和 GUI 差异。

## 建议集成到 GitHub 仓库

将三个 Markdown 文件放入项目 `docs/` 目录。建议在根目录 `README.zh-CN.md` 增加：

- [快速上手](docs/QUICK_START.zh-CN.md)
- [完整使用手册](docs/USER_GUIDE.zh-CN.md)
- [Markdown 语法与特色标记](docs/MARKDOWN_SYNTAX_REFERENCE.zh-CN.md)

GitHub Pages 官网的“使用文档”入口可链接到仓库中的用户手册，或另建文档导航页。

## 重要内容边界

Weavien 支持常见 Markdown/GFM 语法，但不宣称完整 GFM 合规。Callout、数学公式、Mermaid 和 mindmap 等特色语法均在语法参考中单独标注；不把任意 HTML、复杂表格合并或未验证扩展写成承诺功能。
