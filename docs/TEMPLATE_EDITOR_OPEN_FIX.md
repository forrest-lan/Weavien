# 每日模板在主编辑器打开修复

基线：Weavien-2.4.7-Settings-Daily-Open-Fix-flat-source。

根因：主窗口的模板编辑事件监听器调用 workspaceFiles.openPath，但 createWorkspaceFilesPanel 返回对象不包含该方法。独立模板窗口收到文件准备成功即提示已打开，并未收到主编辑器加载结果。

改动：
- js/shell/daily_editor_requests.js 新增小型请求适配器，复用注入的主编辑器 openDocument 流程；js/main.js 用此适配器替换原两个事件监听器。
- runtime/bridge.py 为模板打开请求生成 requestId，区分 pending/opened/failed；拒绝无效和重复完成请求；补全每日安排旧事件的转发。
- hosts/native_shell_api.py 暴露主窗口完成确认；hosts/daily_template_window.py 只查询本次打开结果，15 秒内未确认则提示失败。成功才关闭模板窗口，失败保留；修复新建模板后的同一打开入口。
- 内置模板仍通过原 DailyTemplateService 复制为自定义 Markdown，重试复用副本；未修改原始内置模板。
- 重新生成 public/bridge 的 HTML 和 JS 压缩资源。

验证：43 项 JS 测试通过（含真实打开回调成功、取消及读取异常的状态确认）；21 项 Python 测试通过（含 requestId 匹配、失败、重试和副本路径复用）；verify_bridge_assets.py 全部通过；ZIP 完整性通过。

未验证：Windows WebView2 实际窗口切换和焦点。请验证：内置模板/自定义模板/新建模板点击编辑后，管理窗关闭，主窗口出现对应文档标签；编辑并保存后能重新读取；主编辑器忙碌时保留管理窗并显示原因。
