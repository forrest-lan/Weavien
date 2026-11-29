# OFES 自治单元与 Adapter 清单

## 核心元素

| Element | 现有权威/实现 | 主要能力 | 并发 |
| --- | --- | --- | --- |
| `weavien.platform` | PluginRuntime Shell snapshot/command | 展示、交互转发 | shared |
| `weavien.editor` | DocumentAPI / Editor Bridge / CM6 | 快照、修改提案 | serialized |
| `weavien.document` | DocumentWorkspace | 文档读取 | shared |
| `weavien.ai` | AIService | 摘要、Daily plan | shared |
| `weavien.knowledge` | RagBridge | 本地检索 | shared |
| `weavien.daily_templates` | DailyTemplateService | 模板列表、读取 | shared |
| `weavien.workspace` | HostRuntime / FileSystemService | 工作区发现 | shared |
| `weavien.storage` | FileSystemService | 受权限约束的 Markdown 写入 | side-effect serialized |
| `unit.knowledge` | 现有 RAG Adapter | 工作台检索 | shared |
| `unit.analysis` | 现有 AIService Adapter | 基于来源的分析 | shared |
| `unit.summary` | 现有总结 Adapter | 预览 Markdown | shared |

`NestedCompositionElement` 将已验证组合再次暴露为普通 Functional Element，因此可以继续参加更高层组合。

## PluginRuntime 映射

所有插件使用统一规则 `plugin.<PluginManifest.id>`；Adapter 不拥有插件生命周期。

| Plugin | OFES Element | 真实实现/贡献 |
| --- | --- | --- |
| `weavien.markdown` | `plugin.weavien.markdown` | FormatParserRouter / ContentRegistry |
| `weavien.org` | `plugin.weavien.org` | Org parser PoC |
| `weavien.workspace-status` | `plugin.weavien.workspace-status` | workspace command |
| `weavien.document-tools` | `plugin.weavien.document-tools` | verified document tools |
| `weavien.official-document` | `plugin.weavien.official-document` | official document type/checker/layout |
| `weavien.export` | `plugin.weavien.export` | OfficeExportService / ExportRegistry |
| `weavien.image-assets` | `plugin.weavien.image-assets` | ImageAssetService integration |
| `weavien.markdown-standardization` | `plugin.weavien.markdown-standardization` | MarkdownStandardizationService |
| `weavien.document-import` | `plugin.weavien.document-import` | MarkItDownImportService |
| `weavien.daily-workbench` | `plugin.weavien.daily-workbench` | existing Daily shell controller |
| `weavien.ai` | `plugin.weavien.ai` | existing AI panel descriptor |
| `weavien.official-ui` | `plugin.weavien.official-ui` | official tools descriptor |
| `weavien.renderers` | `plugin.weavien.renderers` | existing renderer descriptors |
| `weavien.rag-knowledge` | `plugin.weavien.rag-knowledge` | RagService / Agent tools |

每个 Adapter 提供：

- `plugin.status`
- `plugin.contribution.describe`
- 有 command 时提供 `plugin.command.invoke`

调用会验证贡献确由该插件声明，并要求原插件权限。相同名字同时作为 command 和 integration 时使用带 kind 的资源 ID，不发生重复注册。

## 导入/导出覆盖

- Import：DOCX、DOCM、PDF 继续走 Microsoft MarkItDown；TXT、MD、Markdown 保持文本内容；`parse_many` 与 `document.import.batch` 复用同一个逐文件 parse 路径。
- Export：DOCX、HTML、PDF 继续由 `OfficeExportService` 与 `ExportRegistry` 提供。
