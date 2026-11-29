# Weavien 2.3.3 单窗口 UI 改造报告

## 结果

OFES 不再创建独立 pywebview 窗口，也不再调用 `window.open`。顶部入口在
主页面打开全区域 `ofes-workspace` View Host；关闭按钮和 Esc 都只切换该
View Host。它不是 Document Tab，也不会调用编辑器创建、销毁或文档切换接口。

原 CM6 DOM、Workspace、Tab、左右侧栏和 AI 助手 DOM 始终留在原位。OFES
视图打开与关闭只改变 overlay 的 hidden 状态和一个 body class，因此光标、
选区、滚动、未保存文本与助手会话不需要序列化或重建。

## 删除与复用

- 删除 `hosts/ofes_observer_window.py`。
- 删除 `RuntimeBridge`、`NativeShellAPI` 和 `app.py` 中的 OFES 子窗口生命周期。
- 复用 `mountOFESWorkbench`、动态 UI renderer、原 `RuntimeBridge` 与同一 Python runtime。
- HTTP、pywebview 和 Direct Bridge 仍共享 `index.html` 与 `js/main.js`；
  `public/bridge/main.html`、`main.js.gz` 已用官方构建脚本重建。

## 验证

Node 测试验证入口不使用 `window.open`、不增加 Tab、不触碰编辑器状态，并验证
打开、Esc/按钮关闭和销毁行为。Python 测试验证 `app.py` 只有一个主窗口创建点，
且已无 OFES 观察窗口模块和 API。

说明：本次“单窗口”改造范围是 OFES 观察/协作入口。项目原有、由用户显式打开的
AI 模板编辑器和每日模板管理辅助窗口未重构，以免改变已验收功能；见已知问题。
