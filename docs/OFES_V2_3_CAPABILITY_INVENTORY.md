# Weavien 2.3 Capability Inventory

审计基线：`Weavien-2.2.1-OFES-Existing-Chain-Integration.zip`，SHA-256
`F5887D2EFE6540F1653576278525D446EB3511B2B718BC6286AE9A98CD1BA0A9`。
原始 ZIP 保留在工作副本根目录且不覆盖。当前环境没有 `git` 可执行文件，无法创建或核验分支；本次在 ZIP 的独立解压副本中实施。

分类：A=自治边界完整；B=已有 Adapter、部分契约/生命周期仍受宿主限制；C=仍与主程序组合根或 UI 强耦合；D=尚未纳入 OFES。

| 功能 | 原实现 / 调用入口 | 依赖与耦合 | OFES 状态 | 分类与缺口 |
|---|---|---|---|---|
| CM6 / Editor Bridge | `js/editor/index.js`、`DocumentProtocolAPI`、AI 结果 applyChanges | CM6 独占 selection/cursor/transaction；JS shell 提供上下文 | `weavien.editor` 提供 snapshot、selection、insert/replace/transaction proposal | A；写操作只生成 Proposal，确认与 CM6 apply 仍由原链负责 |
| DocumentAPI | `weavien/interfaces/product_api.py`、`document_api.py` | DocumentWorkspace/ProductKernel/FileSystemService | `weavien.document` + `weavien.editor` | A；未复制 Store |
| FileSystemService | `runtime/files.py`、`RuntimeBridge.workspace_operation` | workspace root、系统回收站、文件对话框 | `weavien.files` 与旧 `weavien.storage` | A；create/write/move/delete 均要求 operation permission + confirmed |
| Workspace | `runtime/host.py`、`runtime/bridge.py`、workspace tree UI | HostRuntime/current directory | `weavien.workspace` | B；动态切换工作空间后需重建有根路径约束的 Adapter |
| AIService | `services/ai/model_service.py`、`RuntimeBridge.ai_stream_task` | Provider registry、用户配置、流事件 | `weavien.ai`: generate/rewrite/analyse/continue/summarize | A；直通和组合共享同一实例，真实模型取决于用户配置 |
| RAG | `services/knowledge/rag_service.py`、RAG product plugin | SQLite 索引、RagBridge | `weavien.rag`: search/retrieve/cite/context；保留返回的 citation ID | A；无索引时真实报告不可执行，不伪造来源 |
| PluginRuntime | `weavien/core/plugin_runtime.py` | Manifest、grants、ContentRegistry | platform element + 每插件动态 Adapter | A；仍是唯一插件生命周期权威 |
| ContentRegistry | `weavien/core/content_registry.py` | PluginRuntime contribution attach/detach | 通过 PluginRuntime/Platform 间接发现 | B；不是独立业务 Element，避免第二 Registry |
| FormatParserRouter | `weavien/core/format_router.py` | ContentRegistry format parsers | `weavien.document-io` 标注其所有权，复用 importer/export | B；通用 convert 仍由已注册 importer 格式集合决定 |
| 导入/转换 | `services/importer/markitdown_importer.py`、document-import plugin | 可选 MarkItDown 依赖 | document.import/document.convert | A（支持格式内）；未安装可选依赖时返回真实错误 |
| HTML/PDF/DOCX 导出 | `runtime/office.py`、export product plugin/registry | 文件对话框、printer、python-docx | document.export.html/pdf/docx | A；复用同一 OfficeExportService，PDF 可能按原逻辑降级 HTML |
| Daily Workbench | Python product plugin + `js/daily_*` | PluginRuntime、模板、RAG/AI | plugin Adapter + daily template Element | B；主 UI 模块仍由 shell 初始化，但插件启停权威未复制 |
| Quick Capture / Note Capsule | `js/note_capsule.js`、RuntimeBridge append endpoint | FileSystemService、notes index refresh | 可由插件贡献发现，尚无专用标准 Operation | D；保持原功能独立运行 |
| Official document | product plugin + Office service | PluginRuntime、DocumentAPI、export | 动态 plugin Element | B；命令契约可发现，尚未拆成细粒度 OFES composition |
| Image assets | product plugin + host I/O | PluginRuntime、Editor API | 动态 plugin Element | B；插入仍必须通过原 Editor API |
| Markdown standardization | product plugin/service | PluginRuntime command | 动态 plugin Element | A（插件自治） |
| OFES workbench | `real_capabilities.py` + main workspace | Coordinator/CompositionEngine/RAG/AI/files | 真实 RAG→AI→summary→optional writer | A；2.3 同时接到原 AI 助手，不再是唯一入口 |

## 全局变量 / main.js 耦合结论

- Python 组合根 `app.py` 仍负责创建一次 HostRuntime、AIService、DocumentAPI、PluginRuntime 与 OFES Adapter；这是实例装配，不是业务超级控制中心。
- `js/main.js` 仍装配 shell UI；能力执行合法性、关系授权与 composition 执行均在 Python OFES 层验证。
- Quick Capture、Daily 的部分呈现仍是 C/B 边界，未在本轮为追求数量而复制实现。

