# Weavien 2.3.3 自治单元与 Adapter 清单

| 单元 | Operation | 真实依赖 | 输出与边界 |
|---|---|---|---|
| `unit.knowledge` | `knowledge.search` | 共享 `RagBridge` / `RagService` | 只读资料包、来源、citation；无文件副作用 |
| `unit.analysis` | `analysis.run` | 共享 `AIService` | 结构化事实/推断/风险；无编辑权 |
| `unit.summary` | `summary.create` | Python summary element | Markdown 预览；不保存 |
| `unit.document-writer` | draft/check/confirmed write | 既有 storage adapter | 默认未激活；写入需关系授权与用户确认 |

复用的 Weavien adapters 包括文档 Workspace、AIService、FileSystemService、
DailyTemplateService、知识服务与 DocumentAPI。`workspace_root` 可接收动态 provider，
因此切换 Workspace 后，检索和保存都在操作时解析当前根目录，而不是沿用启动快照。

自治边界未改变：单元可独立调用；协调器只校验契约、关系和授权；解除关系不会销毁
单元；AI 没有协调器或编辑器特权；CM6 仍是 selection/cursor/transaction 权威，
原始 Markdown 文件仍是内容源。
