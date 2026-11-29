# Weavien 2.0 — Daily Workbench Template Manager v1.5

日期：2026-11-07
基线：`Weavien-2.0-Daily-Workbench-Markdown-Templates-v1.4-flat.zip`

## 用户反馈与调整

用户明确指出：模板设置和应用应放在独立窗口，不应占用每日工作主页。本轮按此调整。

## 交互变化

### 每日工作主页
- 移除模板下拉框、应用、重新扫描、设为默认、删除、模板名称输入和保存按钮。
- 只保留一个「工作模板 · 管理与应用」入口。
- 显示当前每日记录使用的模板名称，以及它是否为全局默认。
- 打开模板窗口前先保存当前每日安排，避免窗口打开时丢失草稿。

### 独立模板管理窗口
- 独立可调整大小的原生窗口，不覆盖每日工作页面。
- 左侧显示模板列表；右侧显示名称与 Markdown 正文。
- 支持新建、编辑自定义模板、重新扫描、应用到今天、设为默认、删除；未保存修改在切换或关闭时会提示。
- 内置模板受保护：编辑后另存为自定义模板，不覆盖内置文件。
- 删除默认模板时自动回退到 `daily.default`。
- 应用操作通过 Runtime EventBus 通知主窗口，由主窗口更新当日安排并持久化。

## 架构边界

- 新增 `hosts/daily_template_window.py`，采用独立 pywebview 窗口与最小 API。
- 复用 `DailyTemplateService`、`RuntimeBridge`、`NativeShellAPI` 和既有 settings。
- 没有新增数据库、模板专属存储格式或第二套文件系统接口。
- 主编辑器仍由 CodeMirror 6 管理；本窗口仅负责模板资源的管理，不接管文档编辑器状态。

## 主要改动文件

- `hosts/daily_template_window.py`
- `app.py`
- `runtime/bridge.py`
- `hosts/native_shell_api.py`
- `js/daily/daily_workbench.js`
- `index.html`
- `public/bridge/main.html`
- `css/daily_workbench.css`
- `tests/test_daily_templates.py`
- `tests/daily_workbench.test.cjs`
- 本报告

## 自动化验证

- `node --check js/daily/daily_workbench.js`：通过。
- `node --test tests/*.test.cjs`：62 passed，0 failed。
- `python -m py_compile hosts/daily_template_window.py runtime/bridge.py hosts/native_shell_api.py app.py`：通过。
- `python -m pytest -q tests`：303 passed，1 skipped，57 subtests passed。
- ZIP 完整性与扁平结构：打包后检查。

## 尚需 Windows GUI 验收

1. 点击每日主页的「工作模板 · 管理与应用」，确认弹出独立窗口，主页仍留在原位。
2. 选择模板并应用，确认主页今日安排更新。
3. 新建/编辑/删除自定义模板，关闭后重新打开，确认文件持久化。
4. 将自定义模板设为默认，确认新日期实例从该 MD 模板初始化。
5. 编辑内置模板时确认只会另存为自定义模板。

本轮未执行 Windows GUI 或 PyInstaller EXE 实机测试。
