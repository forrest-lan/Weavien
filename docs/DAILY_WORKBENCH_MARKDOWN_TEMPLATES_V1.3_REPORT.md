# Weavien Daily Workbench — Standalone Markdown Templates v1.3

日期：2026-11-07  
基线：`Weavien-2.0-Daily-Workbench-Templates-v1.2-flat.zip`

## 用户确认的调整

模板内容不再写在 `daily_workbench.js` 或每日设置 JSON 中，改为独立 `.md` 文件，由 Daily Workbench 单独读取。

## 文件结构

```text
templates/
└── daily/
    ├── default.md
    ├── research.md
    └── writing.md
```

内置模板随程序资源打包。自定义模板写入用户数据目录：

```text
%LOCALAPPDATA%/Weavien/templates/daily/custom/
```

开发模式下，用户数据根目录为项目根目录；因此自定义模板位于 `templates/daily/custom/`。

## 加载与保存机制

- `daily_template_list`：只枚举模板文件的 ID、显示名称和内置/自定义属性，不返回正文。
- `daily_template_read`：按模板 ID 单独读取对应 `.md` 正文。
- `daily_template_save`：把自定义模板保存为独立 `.md` 文件。
- `daily_template_delete`：只允许删除自定义模板文件，不能删除内置模板。
- JS 仅保留模板 ID、每日实例内容和全局默认 ID；模板正文不再进入 `dailyWorkbench` 设置。
- 模板选择后点击“应用模板”，才读取 MD 正文并替换当天安排；应用前保留覆盖确认。
- 新的一天首次创建时，从全局默认模板文件读取初始内容。
- 当天的安排保存在 Daily 的按日期状态中，编辑它不会反写模板文件。
- 旧版设置中曾保存在 JSON 的自定义模板会迁移为独立 Markdown 文件，迁移后清理旧的内嵌模板字段。

## Runtime 与打包

- 新增 `runtime/daily_templates.py`，负责模板文件枚举、读取、保存、删除及路径边界校验。
- `RuntimeBridge` 和 `NativeShellAPI` 暴露四个固定模板端点。
- DirectShellAPI 继承同一 NativeShellAPI，因此复用相同接口。
- `Weavien.spec` 将 `templates/` 纳入 PyInstaller 数据资源。
- `tools/verify_windows_bundle.py` 将 `templates/` 纳入完整资源树校验。
- 不依赖当前 Workspace，不改变 Recent Files，不把模板作为文档 Tab 打开。

## 修改文件

- `templates/daily/default.md`
- `templates/daily/research.md`
- `templates/daily/writing.md`
- `runtime/daily_templates.py`
- `runtime/bridge.py`
- `hosts/native_shell_api.py`
- `js/daily/daily_workbench.js`
- `index.html`
- `public/bridge/main.html`
- `Weavien.spec`
- `tools/verify_windows_bundle.py`
- `tests/test_daily_templates.py`
- `tests/test_release_bundle.py`
- `tests/daily_workbench.test.cjs`
- `tests/daily_ai_briefing.test.cjs`

## 测试结果

- `node --check js/daily/daily_workbench.js`：通过。
- `node --test tests/*.test.cjs`：**61 passed, 0 failed**。
- `python -m pytest -q tests`：**300 passed, 1 skipped, 57 subtests passed**。

覆盖了：
- 内置模板由真实 MD 文件读取。
- 自定义模板独立写入用户数据目录。
- 模板列表不携带正文，正文按需单独读取。
- 自定义模板可保存、重新读取、删除。
- 路径穿越 ID 被拒绝。
- Runtime / NativeShellAPI 端点可用。
- 旧版设置模板迁移为 MD 文件。
- 每日设置不再保存模板正文。
- 全部既有 JS/Python 测试通过。

## 尚待 Windows GUI 验收

1. 打开每日工作台，模板列表应显示三个内置模板。
2. 选择“研究工作模板”并点击“应用模板”，正文应从 `research.md` 读取。
3. 编辑当天安排，不应改变 `research.md`。
4. 保存自定义模板后，应在 `%LOCALAPPDATA%/Weavien/templates/daily/custom/` 出现 `.md` 文件。
5. 重启程序后，自定义模板仍应出现在列表中。
6. 设为默认后，新日期首次创建的安排应从该模板文件加载。

## 回滚

恢复本版本涉及的 JS、Python Runtime、HTML、spec 和资源校验文件，并移除 `templates/daily/` 与新增测试文件即可。v1.2 ZIP 保持不变。
