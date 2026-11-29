# Weavien 2.3.2 — Regression Test Report

测试日期：2026-11-10（Asia/Shanghai）。

## 自动化覆盖

- 普通 `index.html` 保留编辑器、AI 入口，不含 OFES 主界面按钮/section。
- 普通 `main.js` 不导入、不初始化 OFES workspace。
- `--ofes-workbench` / `--ofes-lab` 和独立 RuntimeServer 路由仍存在。
- AI 自动路由：单一写作任务直通；复杂证据任务协作；用户强制模式覆盖。
- 协作计划、内嵌授权、执行、暂停、解除和来源/成果展示契约。
- 协作函数不调用 editor、protocol、open/new/activate document 或 Tab API。
- `knowledge_sources_empty`、`ai_provider_unavailable`、`ai_analysis_invalid_json`、`composition_execution_failed` 的专项提示。
- Python 真实 CompositionEngine 测试验证授权前拒绝、授权后执行、真实来源路径与 Markdown 输出。
- direct bridge HTML/压缩 bundle 与源码 DOM/能力标记一致。

## 真实运行结果

- `node --check js/shell/ai_dialog.js`：通过。
- Node 全量 `.test.cjs` / `.test.mjs`：75/75 通过。
- `python -m pytest -q`：426 passed，3 skipped，1 failed，57 subtests passed。
- 唯一失败：`tests/test_note_capsule.py::test_capsule_does_not_follow_existing_symlink` 在创建测试符号链接前因 Windows `WinError 1314` 失败；当前账户缺少符号链接权限，尚未进入产品断言。本次没有修改 Note Capsule。
- direct bridge 由 `tools/build_bridge_assets.cjs` 真实重建：`main.html` 139157 bytes，`templates.html` 27154 bytes。

## 验收项结论

1. 普通启动页面为原编辑器：自动化契约通过。
2. 已打开文档身份/内容保持：协作路径无 Editor/DocumentProtocol 调用；静态边界测试通过。
3. OFES 协作详情展开/收起不改变 Tab：同上；主界面已无 OFES workspace。
4. 左侧文件树、右侧 AI 助手：原 DOM 与初始化保留，既有回归通过。
5. 单能力直通与 OFES 协作：专项 Node/Python 测试通过。
6. 授权、暂停、解除：UI/Bridge action 契约测试通过。
7. HTTP 与 pywebview direct bridge：源码与生成 bundle 一致性测试通过。

未进行真实 WebView2 窗口的人工点击、真实用户 AI provider 长任务或冻结版 Windows 打包；这些不以自动化结果冒充。
