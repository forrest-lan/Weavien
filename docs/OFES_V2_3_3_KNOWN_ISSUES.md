# Weavien 2.3.3 已知问题

## 已完成且真实验证

OFES 主窗口 View Host、真实 RAG、真实 AIService、结构化恢复、三单元 Composition、
AI 助手异步进度、保存预检/覆盖确认、Direct Bridge 重建、完整 Python/Node 回归和
临时文件端到端保存均已真实验证。

## 已完成但仅自动化/Mock 验证

复杂故障注入、暂停/恢复/解除关系及多种模型错误路径由现有 Mock/fixture 自动化覆盖；
没有人为破坏当前用户的真实知识库或模型来复现这些故障。

## 已实现但尚未验证

- 未启动并人工操作 pywebview GUI；CM6 状态保持由 DOM 架构和 Node 行为测试验证。
- 未手工启动 HTTP 开发服务器逐项点击；共享入口和自动化测试已通过。
- 未构建/安装 Windows EXE；本次交付是完整源码 ZIP。
- 未用用户私有 Workspace 做端到端测试，避免读取或修改个人资料。

## 尚未实现或保留限制

- 本次单窗口改造针对 OFES 观察/协作窗口。原有 AI 模板编辑器与每日模板管理器仍可
  在桌面端按用户操作打开辅助 pywebview 窗口；若“全应用任何功能都绝不允许辅助
  窗口”是硬性要求，这两项需在后续迁移为主窗口 View Host。
- `knowledge_store_missing` 在正常启动时很少出现，因为原 `RagService` 会创建数据库；
  分类已实现，但真实验收主要覆盖 scope unavailable、index empty 和 no match。
- 本地小模型可能连续两次返回无效 JSON；系统会明确失败，不会进一步自动重试。
