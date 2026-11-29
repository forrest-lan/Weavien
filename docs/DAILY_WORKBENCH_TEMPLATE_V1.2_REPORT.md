# Weavien Daily Workbench — Template & Independent Surface v1.2

日期：2026-11-07
基线：`Weavien-2.0-Knowledge-Discovery-Synthesis-v1.1-flat.zip`

## 本次目标

根据用户确认：
- 同时支持全局统一模板和多种用户自定义模板。
- 每日工作台独立于 Markdown 文档 Tab，不作为文档打开，不进入文档 Tab 列表，不替换当前编辑文档。
- 每天生成独立的每日工作内容，模板复用不意味着跨日覆盖。

## 实现内容

### 1. 模板库
内置三种模板：
- 默认每日模板
- 研究工作模板
- 写作工作模板

支持：
- 选择模板并应用到当天。
- 将当前编辑的今日安排保存为命名模板。
- 将任意内置/自定义模板设为全局默认模板。
- 删除自定义模板。
- 应用模板前确认覆盖当前安排。
- 删除模板不影响已生成的历史每日记录。

### 2. 全局默认与每日独立实例
- 全局模板库和 `defaultTemplateId` 保存在现有 Daily 设置状态中。
- 新的一天首次建立记录时，复制全局默认模板内容。
- 每日内容保存在对应日期的 `days[date]` 中。
- 修改当天安排不会反向修改模板。
- 修改默认模板只影响之后新建的每日记录，不重写历史记录。
- 旧版本设置可向前兼容；旧的每日安排继续保留。

### 3. 独立于文档 Tab
- Daily 仍使用现有独立启动入口和固定工作台 surface。
- 工作台不是 Markdown 文件，不创建文档快照，不进入 `document-tab-list`。
- 不替换当前编辑器文档；当前文档仍由 CodeMirror 6 管理。
- 保留既有固定 overlay 和 sidebar 排列，避免无关 shell 重构。
- 当前实现是同一应用窗口中的独立工作台 surface，不是新的操作系统窗口。

## 涉及文件

- `js/daily/daily_workbench.js`
  - 新增内置模板、模板归一化、全局默认选择、每日模板实例化、应用/保存/设默认/删除逻辑。
  - 扩展每日状态持久化，兼容旧数据。
- `index.html`
  - 增加模板选择和管理控件。
- `public/bridge/main.html`
  - 同步桥接页面结构。
- `css/daily_workbench.css`
  - 增加模板管理控件样式。
- `tests/daily_workbench.test.cjs`
  - 增加模板归一化、默认模板回退、Tab 独立性与 AI 计划流测试。
- `docs/DAILY_WORKBENCH_TEMPLATE_V1.2_REPORT.md`
  - 本报告。

## 复用接口

- 现有 `settings_get` / `settings_set`：保存模板库、全局默认 ID 和每日记录，不新建数据库。
- 现有 `setupDailyWorkbench` / `createDailyWorkbenchPlugin`：沿用工作台生命周期。
- 现有固定 `#daily-workbench` launch surface：不把工作台伪装成 Markdown 文档。
- 现有 `runtime.call('ai_stream_task', ...)`：目标驱动计划仍复用本地 AI 流式调用。
- 现有 `persist()` 自动保存链：模板和每日安排沿用同一设置持久化机制。

## 测试过程与结果

### JavaScript
- `node --check js/daily/daily_workbench.js`：通过。
- `node --test tests/*.test.cjs`：**60 passed, 0 failed**。

新增/更新覆盖：
- 内置模板总是存在且不可被同 ID 自定义内容覆盖。
- 自定义模板被保留。
- 无效默认模板 ID 回退至默认每日模板。
- 新的一天初始化为全局默认模板。
- 历史每日记录内容继续保留。
- Daily 不进入文档 Tab 列表。
- AI 计划生成沿用原流式事件并可保存。

### Python
- `python -m pytest -q tests`：**296 passed, 1 skipped, 57 subtests passed**。

## 尚未验证

- Windows 实际 GUI 的模板选择、应用覆盖确认、保存模板、设默认、删除操作。
- 同一工作空间跨日期、跨重启的真实设置持久化验收。
- Bridge/独立运行模式的真实 UI 操作。
- 真实本地模型生成计划的内容质量。
- 本轮没有创建独立 OS 窗口；“独立”指与文档 Tab/文档生命周期分离的应用工作台 surface。

## 对既有功能的影响

- 不修改 CodeMirror 6 核心、编辑器扩展点或 Document API。
- 不修改 Markdown 原始文件，不将每日记录伪装为 Markdown 文件。
- 不改变文档 Tab 的创建、切换和关闭逻辑。
- 不改变 Workspace 文件操作、RAG 索引结构或知识库数据库。
- Daily 现有的待办识别、资料发现、每日简报和速记功能保留。
- 旧每日数据不迁移丢弃；新字段采用兼容归一化。

## 回滚

恢复上述 `js/daily/daily_workbench.js`、`index.html`、`public/bridge/main.html` 和 `css/daily_workbench.css` 即可。测试与报告文件可随回滚版本一并移除。此前 v1.1 ZIP 保持不变。
