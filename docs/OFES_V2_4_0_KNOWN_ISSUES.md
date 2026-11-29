# Weavien 2.4.0 — 已知问题与未验证事项

> 2.4.1 更新（2026-11-12）：已修复本轮实机反馈的
> “复合主题总是 knowledge_no_match”与“OFES 打开后无法切换 Tab”。
> 详见 `docs/OFES_V2_4_1_FIX_REPORT.md`。以下未验证事项仍然有效。

## 1. 已实现并通过自动化验证

- 单窗口启动：录制型 pywebview 下 `app.main` 只创建一个主窗口；OFES 不创建窗口。
- OFES Overlay 生命周期：真实前端模块 + 最小 DOM 测试证明编辑器 DOM/文本不被重建。
- Direct Bridge 产物一致性：元素 ID、菜单、版本、bootstrap、gzip、禁止标记全部通过。
- RAG 真实索引与 citation：真实 SQLite/FTS、workspace scope 切换清理、错误分类。
- 租约状态机、幂等释放、generation fencing、回调超时/退避/上限、SQLite 日志迁移与备份。
- 重启恢复：中断 release 转 retry_pending、未绑定 handler 不报告成功、过期租约识别。
- Drain 协议：在途令牌、超时证据、并发/重复 drain、失败证据、强制终止审计。
- 完整 Python 与 Node 回归（数字见测试报告）。

## 2. 已实现但未在真实 GUI 实测

- **Windows GUI 未实测**：本环境受限令牌下 pythonnet 无法初始化
  （`Failed to initialize Python.Runtime.dll` / `Win32Exception: 拒绝访问`）。
  因此无法声称“真实点击 OFES 只出现一个窗口”已人工通过；
  提供 `tools/verify_single_window_gui.py` 供用户在正常桌面运行。
- HTTP 浏览器模式未人工逐项点击。
- 未构建 Windows EXE；本次交付为源码 ZIP。

## 3. 已实现但未用真实模型验证

- 本环境无 llama.cpp / GGUF，`--mode full` 如实返回 `ai_provider_unavailable`（退出码 2）。
- 结构化 JSON 与一次恢复路径由既有 mock 测试和测试替身 E2E 覆盖，
  但真实小模型行为未验证。
- 无真实用户私有 Workspace / 知识库测试；测试使用合成 Markdown 与临时 SQLite。

## 4. 明确的工程边界

- 跨主机分布式锁/共识**未实现**。单进程内互斥可靠，多协调器共享 SQLite 日志只提供
  恢复证据；不引入 Redis、消息队列等新基础设施。
- 未绑定 release handler 的租约只能等待资源所有者重新绑定，不能自动释放；
  这是有意的安全选择，不是缺陷。
- 模板编辑器与每日模板管理器仍按用户显式操作打开辅助窗口，属于既有产品行为，
  不属于 OFES 双窗口问题。
- Direct Bridge 官方构建脚本依赖 esbuild；本轮环境无法运行 npm（受限令牌 EPERM），
  因此只做了版本标签同步与等价性校验。任何前端逻辑改动都必须重新构建并复验。
- `tools/package_windows_release.py` 的 `VERSION = 'v1.0.0'` 是 Windows 打包工具的
  历史常量，与产品版本无关，本次未改动（对应既有测试也断言该值）。

## 5. 发布判断

**未达到发布门槛。** 2.4.0 可作为源码升级交付与继续验收的基线，不能标记为已发布。