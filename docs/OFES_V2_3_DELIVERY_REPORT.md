# Weavien 2.3.0 — Unified Capability Integration Delivery

## 已完成且真实验证

- 原始 2.2.1 ZIP 保留并记录 SHA-256；2.3 使用独立解压工作副本。
- 新增统一 `CapabilityGateway`，复用既有 ElementRegistry、CapabilityRegistry、OFESCoordinator、IntentCompositionService 与 CompositionEngine。
- 原 AI 助手增加直通/OFES 协作选择，先展示职责与权限，明确确认后执行，结果返回同一助手界面。
- RAG → AI 分析 → Markdown 报告组合使用真实临时 SQLite 索引、真实 RagBridge、真实 CompositionEngine；引用路径与 ID 可追踪。
- FileSystemService 的 create/write 使用真实临时目录验证；未确认写操作被拒绝。
- 原功能回归：排除操作系统不允许创建 symlink 的单个测试后，426 passed、3 skipped、1 deselected、57 subtests passed；Node 69 passed。

## 已完成但仅 Mock / contract fake 验证

- AI generate/rewrite/analyse/continue/summarize 的模型输出使用明确 Mock/Fake AI contract 验证；服务实例共享和调用路径真实。
- RAG citation-preservation 单测中的 provider 为显式 fake；另有 SQLite/RagBridge 集成测试覆盖真实检索传递。
- document selection/proposal 与 import/export Operation 完成接线并由既有回归覆盖组合根启动；本轮未用 GUI 实际点击全部操作。

## 已实现但尚未验证

- 用户真实 AI Provider 上的风险分析质量与长时间运行反馈。
- pywebview 中协作确认、Markdown 结果预览、CM6 插入/替换的人工完整演示。
- HTML/PDF/DOCX 三种 Gateway Operation 的系统文件对话框与真实 PDF printer 验收。
- 冻结版 Windows onedir/portable 构建。

## 尚未实现

- Quick Capture 专用标准 OFES Operation（原功能保持独立可用）。
- 任意自然语言到任意 DAG 的自由规划；当前只接受可验证契约，research-to-report 使用已验证 topology。
- 跨进程统一事件持久化；现有 relation/execution history 与恢复日志保持各自既有权威。

## 修改文件

- 核心：`weavien/ofes/capability_gateway.py`、`weavien/ofes/weavien_adapters.py`、`weavien/ofes/__init__.py`
- 组合根/桥：`app.py`、`runtime/bridge.py`、`hosts/native_shell_api.py`
- UI：`js/shell/ai_dialog.js`
- 测试：`tests/ofes/test_v23_capability_gateway.py`
- 文档：本轮 `OFES_V2_3_*` 文档与 `README.zh-CN.md`

## 原有接口复用

AIService、RagBridge/RagService、DocumentAPI/DocumentProtocolAPI、CM6 Editor Bridge、FileSystemService、OfficeExportService、MarkItDownImportService、PluginRuntime、ContentRegistry、FormatParserRouter、FunctionalElement、OFESCoordinator、CompositionEngine、CapabilityRegistry、EventBus。

没有建立第二 Coordinator、Registry、权限系统、编辑器、文件服务、RAG 索引、AI runtime 或导出实现。

## 原功能影响

默认 AI 执行模式仍是“单能力直通”；原 AI stream、编辑器、RAG、插件、Daily、导入导出路径未被替换。新增能力为渐进接入。关闭/不使用 OFES 协作时，原功能继续使用原调用入口。

## 交付物

- 扁平源码 ZIP：`Weavien-2.3.0-Unified-Capability-Integration.zip`
- SHA sidecar：同名 `.sha256`
- 能力地图、Gateway 架构、测试报告、已知问题与回滚：`docs/OFES_V2_3_*`

