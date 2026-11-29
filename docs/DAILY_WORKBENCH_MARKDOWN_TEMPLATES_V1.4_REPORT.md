# Weavien Daily Workbench — Markdown Template Refresh v1.4

日期：2026-11-07
基线：`Weavien-2.0-Daily-Workbench-Markdown-Templates-v1.3-flat.zip`

## 本轮目标

在 v1.3 的独立 Markdown 模板机制上，补齐外部编辑/新增模板后的刷新流程，并让 Markdown 文件标题成为模板显示名称的权威来源。

## 修改内容

1. Daily 模板工具栏新增「重新扫描 MD 模板」操作。
2. 点击刷新只重新读取模板目录清单，不读取模板正文，不替换当前每日安排，也不改变当前模板选择（若该模板仍存在）。
3. 内置模板列表名称改为从对应 `.md` 文件的一级标题 `# ...` 读取；用户修改 Markdown 标题后，刷新目录即可同步显示名称。
4. 应用模板仍会在用户明确点击「应用模板」时重新读取 MD 正文，避免使用旧缓存内容。
5. Daily 与 Bridge 两种界面同步增加刷新入口。

## 涉及文件

- `runtime/daily_templates.py`：内置模板显示名从 Markdown H1 读取。
- `js/daily/daily_workbench.js`：新增刷新模板目录操作。
- `index.html`：增加刷新按钮。
- `public/bridge/main.html`：同步刷新按钮。
- `tests/test_daily_templates.py`：验证内置模板名称来自 MD 文件。
- `tests/daily_workbench.test.cjs`：验证外部新增模板刷新后可见且不会覆盖当天编辑内容。
- `docs/DAILY_WORKBENCH_MARKDOWN_TEMPLATES_V1.4_REPORT.md`：交付报告。

## 复用接口

- 复用现有 `daily_template_list` Runtime 端点重新枚举文件。
- 复用 `daily_template_read`，应用时读取最新 Markdown 正文。
- 复用现有 Daily 状态保存机制；刷新目录不触碰每日安排。
- 不新增数据库、索引、文件操作接口或插件系统。

## 测试过程与结果

- `node --check js/daily/daily_workbench.js`：通过。
- `node --test tests/*.test.cjs`：**62 passed, 0 failed**。
- `python -m pytest -q tests`：**301 passed, 1 skipped, 57 subtests passed**。
- ZIP 完整性及扁平目录结构检查：待打包后执行。

## 尚未验证

- Windows GUI 实际点击刷新后，外部新增/改名的模板是否即时出现在下拉列表。
- Windows 用户数据目录中模板文件的实际编辑体验。
- PyInstaller 最终便携包的资源读取（本轮未重新构建 Windows EXE）。

## 对既有功能的影响

- 不改变模板保存/删除语义。
- 不改变每日实例内容和全局默认模板 ID。
- 刷新不会自动应用模板，不覆盖用户当天内容。
- 不改变文档 Tab、CodeMirror 6、Workspace 或 RAG 行为。

## 回滚

恢复上述 JS、Python、HTML 文件即可；v1.3 模板文件及 Runtime 接口保持不变。
