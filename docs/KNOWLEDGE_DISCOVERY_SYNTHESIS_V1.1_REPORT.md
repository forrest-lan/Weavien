# Weavien Knowledge Discovery — 研究资料提炼 v1.1

日期：2026-11-07
基线：`Weavien-2.0-OFES-v0.2-real-adapters-flat.zip`
范围：在现有 Daily Workbench 知识关联入口上，改进“资料发现 → AI 提炼观点 → 形成可审阅摘要草稿”的交接。

## 目标

让用户能够围绕今日方向/研究主题查找已有资料，并将有真实来源的摘录交给现有 AI 面板，生成可审阅的知识摘要草稿。此改动不新增知识库、不写入原始资料，也不自动创建摘要文件。

## 修改内容

1. 将 Daily Workbench 的操作名称从“交给 AI 整理”改为“提炼观点与摘要”，明确结果类型。
2. 更新提示文案，说明检索依据今日方向；特定研究主题可填写在下方“今日方向”字段。
3. 新增纯函数 `buildKnowledgeSynthesisPrompt(evidence, topic)`：
   - 仅接受具有真实 `path` 和 `snippet` 的来源。
   - 最多纳入 5 条来源。
   - 保留来源编号 `[S1]`、标题、路径、可选标题位置和受限长度摘录。
   - 要求区分资料事实、跨资料归纳和 AI 推断。
   - 要求指出资料范围局限、分歧、证据缺口和待核实问题。
   - 生成资料范围、核心观点、共同主题、分歧、综合摘要和后续研究问题等结构。
   - 明确禁止模型修改、创建、移动或保存文件。
4. 发现结果仍使用原有来源路径和摘录；UI 仍显示来源并通过现有打开文档流程定位原文。
5. 提示词控制在 3000 字符以内，低于现有 AI 面板 `prefillQuestion` 的 3200 字符截断限制。

## 涉及文件

- `js/daily/daily_workbench.js`：新增摘要提示词构建函数，保留来源标题位置，调整 AI 交接内容。
- `index.html`：更新按钮与说明文案。
- `public/bridge/main.html`：同步桥接模式使用的界面文案。
- `tests/daily_workbench.test.cjs`：增加提示词边界、来源引用、禁止写入、端到端交接测试。
- `docs/KNOWLEDGE_DISCOVERY_SYNTHESIS_V1.1_REPORT.md`：本报告。

## 复用的现有接口

- `protocol.runProductCommand('knowledge.discover_related', query, 5)`：使用现有产品命令检索。
- `RagService.retrieve('mixed', ...)`：继续复用既有笔记与知识库索引、引用元数据。
- `ai.prefillQuestion(prompt)`：通过 `js/main.js` 注入现有 AI 侧栏，只预填问题并打开面板，不自动发送。
- `openAndLocate(path)`：沿用现有文档打开与定位流程。
- 原始 Markdown 文件仍是唯一内容源；没有建立第二套索引或文件操作接口。

## 测试过程与结果

### JavaScript
命令：
`node --test tests/daily_workbench.test.cjs`

结果：**24 passed, 0 failed**。

新增覆盖：
- 来源缺失的记录被排除。
- 来源编号与路径保留。
- 事实/推断、分歧和证据缺口要求存在。
- 提示词长度有上限。
- AI 交接使用检索结果，并明确禁止写入。
- Daily 与 Bridge 两种界面文案同步。

语法检查：
`node --check js/daily/daily_workbench.js`：通过。

JavaScript 其他全量测试未在本次重复执行；本次相关的 Daily Workbench 测试已完整执行。

### Python
命令：
`python -m pytest -q tests/test_daily_knowledge_discovery.py tests/test_capsule_knowledge_integration.py tests/test_ai_knowledge_scope.py tests/test_rag_knowledge_plugin.py tests/test_daily_workbench_contract.py`

结果：**21 passed**（本次改动相关的定向回归）。

完整 Python 回归：`python -m pytest -q tests`，结果 **296 passed, 1 skipped, 57 subtests passed**。

## 尚未验证

- Windows GUI 实际交互。
- 用户当前配置的本地模型真实摘要质量、来源引用准确性和长文处理效果。
- 不同资料目录下的检索召回率；当前仍受现有 RAG 索引范围与 top-5 结果限制。
- 当前入口依托 Daily Workbench 的“今日方向”字段，尚未成为可从任意页面直接调用的独立研究工作流。
- 尚未实现 AI 结果的结构化预览、用户确认后另存为 Markdown 的完整交互。

## 对原有功能的影响

- 不修改 CodeMirror 6、DocumentAPI、Editor Bridge 或文档内容。
- 不修改 RAG 检索实现、索引结构或知识库数据库。
- 不修改 Daily Workbench 的状态持久化、待办识别、今日安排或每日简报逻辑。
- 不自动发送 AI 请求；仍由用户在 AI 面板确认发送。
- 不创建、覆盖、移动或删除文件。
- 仅改变知识发现按钮文案和交给 AI 的提示词结构。

## 回滚

本次改动集中在上述三个运行文件和一个测试文件。回滚时恢复这些文件即可；原始基线 ZIP 未被修改。
