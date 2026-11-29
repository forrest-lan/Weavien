# Weavien RC Clean 架构

CodeMirror History owns native editing history. WorkingJournal owns unacknowledged transactions. No Unit or Block may bypass the generic editor protocol.

Source → Metadata → Structure / Unit → Presentation → Interface → Editor Adapter → CodeMirror。

Source 的持久化权威为 DocumentStore。DocumentWorkspace 管文档身份、顺序和活动文档。WorkingJournal 管尚未确认的操作，commit 按 documentId 和 baseRevision 路由。恢复文件是 Source Store 的原子检查点，不属于 Runtime settings。

Metadata 提供 filename、title、titleCandidate、titleOrigin。YAML title 优先，其次用户设置；候选只提示。`#` / `##` 保持正文语义，设置标题不提交正文 mutation。

Structure / Unit 由 Markdown 扩展产生语义。Presentation 提供临时显示和 Source 锚点。大纲消费适配器已校验的语义锚点，形成有序模型，通过 editor.navigateTo 定位。表格 Inline Math 复用现有 Inline Unit，不建立单元格 Source。

Interface 管交互和 I/O。AI Session / Review Result 按 documentId 隔离。结果绑定 sourceRevision、offsetSpace、范围；作者确认后经 Proposal 校验与 editor.applyChanges 写回。正文修改只使旧结果 outdated，不自动调用 AI。

CodeMirror 管原生选区、Undo/Redo、IME、滚动；本次未修改 Editor Core。editor.config / cm.config 是编辑器设置边界，产品 CSS 只作用于 Shell。native undo/redo history 与 pending transaction journal 独立：历史走 CM，提交与冲突走 WorkingJournal。结构化操作遵守 UNIT-BLOCK RULE，不能用渲染错误修复反写 Source。

## 当前入口（Preview 2）

本页记录历史 RC Clean 的不可变架构原则；**当前实际代码地图**以 [`START_HERE.md`](START_HERE.md) 为准。新增中文 Markdown 快捷输入归 Editor Adapter 操作能力，不属于 GFM parser、Source 自动规范化或声明式 `cm.config`。
